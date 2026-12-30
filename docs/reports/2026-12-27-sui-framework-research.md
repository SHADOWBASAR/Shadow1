# PKG-157 — Sui-/Framework-Primärquellen-Recherche: Sui-CLI-Forking, Movy, PARALLAX/sui-fork-real, Sparse-Leontief/Multidim, defensive Bug-Bounty-Methoden

**Task-ID:** PKG157-SUI-RESEARCH  
**Datum:** 2026-12-27 (Europe/Berlin)  
**Agent:** shadow-lead-research (Collector-Run, Subagent)  
**Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt`, Branch `feat/openclaw-sync`; HEAD bei Arbeitsbeginn `197aa340` (fix(pkg157): accept type origin upgrade families); während des Laufs kam der fremde Commit `c36b3293` (docs(pkg157): record successful upgrade differential control) hinzu — von diesem Auftrag unberührt  
**Auftrag:** Recherche ausschließlich offizieller/primärer Quellen zu Sui-CLI-Forking, Movy-Funktionen, PARALLAX/sui-fork-real, Sparse-Leontief/Multidim und defensiven Bug-Bounty-Methoden; strikte Trennung von belegter Fähigkeit, unbewiesener Projektannahme und offensiver Live-Ausführung.

**Schutzregeln eingehalten:** keine Codeänderung, kein VM-/DB-/Graph-Zugriff, keine Mainnet-Transaktion, keine offensive Live-Ausführung, keine unbelegten Zero-Day-/Reward-Behauptungen, keine fremden Dirty-Dateien verändert. E2=0, E3=0, full_loop_accepted=false bleiben verbindlich. Die 19 modifizierten tracked Dateien und die bestehenden untracked Scratch-Dateien des Worktree wurden nicht angefasst.

## Executive Summary

- **Movy-Upstream vollständig verifiziert:** `github.com/BitsLabSec/movy`, HEAD `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6` == Tag `v0.0.4` == Projektpin (config/frameworks.json). 10 Crates und 10 Subcommands exakt am Upstream-Quellcode bestätigt. Movys Sui-Basis ist **nicht** MystenLabs/sui direkt, sondern der Fork `github.com/wtdcode/sui` (Branch `v1.65.2-fuzz`) plus `sui-rpc` aus `github.com/MystenLabs/sui-rust-sdk` @ `aef7655b`.
- **PARALLAX-Protokollwahl ist upstream-konform:** `SimulateTransaction`, `ExecuteTransaction` und `SubscribeCheckpoints` sind offizielle Methoden des Proto-Packages `sui.rpc.v2` (Proto-Dateien in sui-rust-sdk am Movy-Pin verifiziert). Die offizielle Doku führt zudem eine JSON-RPC-Deaktivierungs-Timeline — die reine gRPC-Architektur des Projekts ist richtungskonform.
- **sui-fork-real hat keinen öffentlichen Upstream:** GitHub-Repo-Suche liefert nur fremde Treffer; config/frameworks.json hält `source=null`/`revision=null`. Der Versionsclaim „1.81.0“ ist nicht tag-belegt (kein `mainnet-v1.81.0`; nächstliegend: `devnet-v1.81.0`, `mainnet-v1.81.1`). Build-Provenienz bleibt der zentrale E3-Blocker.
- **Sparse-Leontief:** Die Projektimplementierung (Neumann-Iteration + 5 Fail-Closed-Guards, Python+Rust+Jetson) ist quellseitig belegt und mathematisch konsistent mit verifizierter Primärliteratur (Leontief 1936, Eisenberg-Noe 2001, DIIM 2006, Hager 1989, Baccelli et al.). Die „Multidim“-Zero-Day-Berichte (24 Befunde, $360,79 Mio. TVL) sind **unbelegte Projektannahmen**; das zugehörige Neo4j-Skript liegt archiviert unter `scripts/_archive_202611/`.
- **Bug-Bounty:** Suis offizielles Programm läuft über **HackenProof** (nicht Immunefi; immunefi.com/bug-bounty/sui = HTTP 404) und verlangt für jede Belohnung einen **testnet-lauffähigen PoC** mit End-Effekt auf ein Asset in Scope. PARALLAX-Lokalfork-Receipts genügen dafür nicht.
- **Dokumentationskorrekturen:** Proto-Package heißt `sui.rpc.v2` (nicht `sui.rpc.v2beta2`); Movy/sui-rpc nutzen tonic 0.14.x/prost 0.14.x, während rust_controller tonic 0.12/prost 0.13 einsetzt (Protokoll-kompatibel, aber keine „exakte“ Versionspassung); das Sui-CLI ist der Crate `sui` (kein separates `sui-cli`-Crate mehr in aktuellen Tags).

## 0. Methodik und Evidenzmarken

- **Geprüfte Quellenarten:** `git ls-remote` (Refs/Tags), GitHub-Contents-API und `raw.githubusercontent.com` an gepinnten Commits, offizielles Doku-Repo `MystenLabs/sui-docs` an gepinntem Commit, offizielle `SECURITY.md` am Release-Tag, Crossref-DOI-Abgleich (`api.crossref.org`), offizielle Bibliotheksdokumentation (SciPy, NVIDIA cuSPARSE, OWASP) sowie Gateway-Lesung des Sui-PR #28952 und der Issues #24096/#21979. **Abrufdatum aller Netzwerkquellen: 2026-12-27.**
- Jeder Treffer nennt **URL, Commit/Version und tatsächlich abgerufenen Dateipfad**; Abschnitt 8 fasst alle Quellen tabellarisch.
- Evidenzmarken: **[BELEGT]** = in diesem Lauf an offizieller Quelle verifiziert · **[PROJEKTANNAHME]** = Projektangabe ohne ausreichenden Nachweis · **[GRENZE]** = bekannte Beschränkung/Drift/Blocker.
- **Offensive Abgrenzung:** kein Angriff, keine Exploit-Reproduktion, kein Fork-Kontakt, keine Sui-Netzwerk-Interaktion in diesem Lauf. PARALLAX-Aussagen sind rein statisch (Quellcode, SSOT-Dateien, öffentliche Doku).

## 1. Sui-CLI-Forking — offizielle Grundlagen

**1.1 CLI-Binary-Crate und Struktur [BELEGT]**  
`crates/sui/Cargo.toml` @ `MystenLabs/sui` Tag `mainnet-v1.85.2` (`e36218779b8cae73cd5cd3bb07d7eef899385fa1`): `name = "sui"`, `version.workspace = true`, `license = "Apache-2.0"`, `publish = false`, edition 2024; weitere Bins `generate-genesis-checkpoint` (`src/generate_genesis_checkpoint.rs`), `ptb_files_tests`, `shell_tests`. Die CLI-Kommandomodule liegen direkt in `crates/sui/src/` (`main.rs`, `client_commands.rs`, `sui_commands.rs`, `keytool.rs`, `validator_commands.rs`, `genesis_ceremony.rs`, `trace_analysis_commands.rs`, …). Ein separates `sui-cli`-Crate existiert nicht: Contents-API-404 für `crates/sui-cli` bei `mainnet-v1.86.1` (`a303423c935923b65499483aaf0a6c53b376cf37`) und main-HEAD (`d2d28392eed1deddadf4a2c8c756b0ac5558ff51`); auch im gefilterten Crate-Listing bei mainnet-v1.85.2 nicht enthalten. Das CLI wird nicht über crates.io verteilt (`publish = false`; der crates.io-Eintrag `sui` ist ein fremdes 0.0.1-Paket).

**1.2 Offizielle CLI-Dokumentation [BELEGT]**  
`MystenLabs/sui-docs` @ `513a58e516f94eb63195d3d9ff6c31eff2c70ef9`, Datei `content/sui/references/cli.mdx` (69 Zeilen): „The complete suite of tools is called the Sui CLI … Sui Client CLI, Sui Keytool CLI, Sui Move CLI, Sui Completion CLI, and Sui Validator CLI.“ Installations-/Versionsverwaltung offiziell über `suiup` (github.com/MystenLabs/suiup). Unterseiten: `content/sui/references/cli/{cheatsheet,client,completion,external-signers,keytool,move,ptb,replay,trace-analysis,validator}.mdx`. Client-Konfiguration: `content/sui/getting-started/onboarding/configure-sui-client.mdx`.

**1.3 Release-Tags [BELEGT]** (git ls-remote, 2026-12-27)  
HEAD `d2d28392…`; `mainnet-v1.69.2`=`33ef98b2…`, `mainnet-v1.81.1`=`e04cf9aa…`, `mainnet-v1.84.2`=`fdbc1e0e…`, `mainnet-v1.85.2`=`e3621877…`, `mainnet-v1.85.3`=`f396059c…`, `mainnet-v1.86.1`=`a303423c…`, `devnet-v1.81.0`=`bf0c491c…`, `devnet-v1.85.0`=`bcea4aef…`. **Kein `mainnet-v1.81.0` und kein `mainnet-v1.69.1` im beobachteten Tagbestand** (gefiltert nach v1.69/1.81/1.84/1.85).

**1.4 Offiziell belegte Fork-Kette von Movy [BELEGT]**  
`Cargo.toml` @ BitsLabSec/movy `5f95c158…`: sämtliche `move-*`- und `sui-types`/`sui-core`/`sui-execution`/`sui-sdk`/…-Abhängigkeiten aus `https://github.com/wtdcode/sui`, Branch `v1.65.2-fuzz` (Branch-HEAD `123bec1250e7fd8e7ced21110af7c0e64ec08eb6`); `sui-rpc` aus `https://github.com/MystenLabs/sui-rust-sdk.git` @ `aef7655b45dcf3747281456f4999542dc52f6af6`; `fastcrypto` @ `d2e2d13b…`; `tonic = "0.14"`, `libafl = "0.15.3"`. Bedeutung: **Movy v0.0.4 steht auf einem Sui-1.65.2-Forschungsfork (wtdcode) plus separat gepinntem sui-rpc-SDK** — ein aktuell gültiges, reproduzierbares Fork-Rezept für Sui-CLI-/VM-Werkzeuge.

**1.5 [GRENZE] Versions-Skew im Projekt**  
Drei Sui-Basen gleichzeitig: Movy-Basis 1.65.2-fuzz (wtdcode), sui-fork-real „1.81.0“ (implementation_plan.md, Zeile 4631), Sui-CLI 1.69.1 (config/frameworks.json, id sui-move-lint) bzw. 1.85.2 (schemas/framework_capabilities_catalog.json, id sui-cli). Protocol-Config-/Move-Bytecode-Kompatibilität (v6/v7) ist über diese Skews nicht garantiert; der ityfuzz-Blocker `UNKNOWN_VERSION` (config/frameworks.json) zeigt genau dieses Fehlermuster.

**1.6 [GRENZE] Flag-Drift `--offline`**  
config/frameworks.json (sui-move-lint) nutzt `sui move build --offline --lint` mit 1.69.1; der Fähigkeitskatalog verbietet `--offline` für 1.85.2. In der aktuellen offiziellen Move-CLI-Doku `content/sui/references/cli/move.mdx` @513a58e5 (163 Zeilen) erscheint weder `--offline` noch `--skip-fetch-latest-git-deps` (Grep leer). Flag-Vokabular pro gepinnter CLI-Version neu validieren.

## 2. Movy-Funktionen

**2.1 Upstream-Identität [BELEGT]**  
github.com/BitsLabSec/movy: default branch `master`, HEAD `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6` == Tag `v0.0.4` == Projektpin (config/frameworks.json, patch_bundle.upstream_revision 5f95c158…, patch_file `patches/movy_v13_intree.patch`, patch_file_sha256 `97057af7317361db32556994bb38c728c60d8c19cb1f698cf30612464e1b0891`, 31 gepatchte Dateien; Patch-Datei lokal vorhanden). Repo-Metadaten: `pushed_at` 2026-08-16, 17 Stars, Beschreibung „State-of-the-art, developer-friendly, open-source move testing framework.“

**2.2 Zehn Crates [BELEGT]** (GitHub-Contents-API `crates/` @5f95c158)  
`movy`, `movy-analysis`, `movy-aptos`, `movy-fork-tests`, `movy-fuzz`, `movy-replay`, `movy-static-analysis`, `movy-sui`, `movy-sui-stds`, `movy-types`.

**2.3 Zehn Subcommands [BELEGT]**  
`crates/movy/src/sui/mod.rs` (75 Zeilen): `SuiSubcommand { TraceTx, Fuzz, fuzz-one, Test, BuildDeploy, ReplaySeed, StaticAnalysis }` — 7 Subcommands unter `movy sui`. `crates/movy/src/analysis/mod.rs` (103 Zeilen): `call_graph`, `export_repo_info`, `type_graph` — 3 Subcommands unter `movy analysis`. Total 10; deckungsgleich mit schemas/framework_capabilities_catalog.json (id movy) und docs/reports/2026-12-24-pkg148-framework-function-map.md Abschnitt 1.

**2.4 gRPC-Client im Upstream [BELEGT]**  
`crates/movy-sui/src/rpc/grpc.rs` (842 Zeilen) @5f95c158 importiert `sui_rpc::proto::sui::rpc::v2::{SimulateTransactionRequest, ExecuteTransactionRequest, GetCheckpointRequest, GetObjectRequest, GetCoinInfoRequest, GetEpochRequest, GetTransactionRequest, ListDynamicFieldsRequest, ListOwnedObjectsRequest, …, ledger_service_client::LedgerServiceClient, state_service_client::StateServiceClient, subscription_service_client::SubscriptionServiceClient, transaction_execution_service_client::TransactionExecutionServiceClient}`. Movy spricht also von Hause aus das offizielle Sui-gRPC-v2-Protokoll — Grundlage für die PARALLAX-Kopplung des Projekts.

**2.5 Dokumentierte Herkünfte (Readme.md @5f95c158) [BELEGT]**  
Executor-/Tracer-Abstraktionen „borrowed from revm“ (github.com/bluealloy/revm existiert, HEAD `61eb0f231227db0a89f9cd2cd976cc372b6e94d1`); statische Analyse „inherited from MoveScan“ (ACM-DOI 10.1145/3650212.3680391; dl.acm.org blockt Automatenabruf mit HTTP 403 — Linkbeleg via Movy-Readme); Fuzzing „learned from Belobog“ (github.com/abortfuzz/belobog existiert, HEAD `33033478cd21704bcf6d13821ff21c0bd25f26f4`); `movy sui test` als forge-ähnlicher Runner, der Objekt- und Typparameter automatisch füllt; LibAFL 0.15.3 als Fuzzing-Kern (github.com/AFLplusplus/LibAFL existiert, HEAD `4bba94591f682c4e8588b0b7fd82b8f5a9ed9df0`).

**2.6 [GRENZE] Offizielle Doku-Website tot**  
Der im Readme verlinkte Webauftritt `https://docs.movy.rs` löst DNS-seitig nicht auf (Abrufversuch 2026-12-27 fehlgeschlagen). Primärquellen sind Readme + Quellcode am gepinnten Commit.

**2.7 [GRENZE] Lizenzlage**  
Upstream-`Cargo.toml` deklariert `license = "GPL-2.0-only"`; die GitHub-API liefert `license=null`, und am Repo-Root existiert **keine** Lizenztextdatei (LICENSE, LICENSE.md, COPYING, COPYING.txt jeweils 404 @5f95c158). Der vendierte, 31-fach gepatchte Stand ist damit ein GPL-Derivat mit lizenztextlosem Upstream. Der offene Patch-Bundle (patches/movy_v13_intree.patch + config/_movy_patch_bundle.manifest) sichert die Quelloffenlegung; bei Weitergabe von Binaries müssen GPL-2.0-Pflichten dokumentiert bleiben.

**2.8 [PROJEKTANNAHME→teilweise belegt] Upstream-Pflege**  
Letzter Upstream-Push 2026-08-16; HEAD == Projektpin. Der Status „Movy Sovereign Core“ (Eigenpflege) ist damit faktisch zutreffend, bleibt aber eine Projektverantwortung: Sicherheits- und Compiler-Fixes müssen selbst nachgezogen werden.

## 3. PARALLAX / sui-fork-real

**3.1 Kein öffentlicher Upstream [BELEGT-negativ]**  
GitHub-Repo-Suche `sui-fork-real` (api.github.com/search/repositories, 2026-12-27): 3 fremde Treffer (Anish2804/hypermesh; mojeebdev/promptvault; ariessa/galene) — keiner ist sui-fork-real. Konsistent dazu config/frameworks.json (id `parallax`, Name „PARALLAX / sui-fork-real“): `source: null`, `revision: null`, Blocker „Exact fork runner implementation/build source and snapshot provenance unresolved. Adapter and historical port claims do not prove local running services.“

**3.2 Offizielle API-Basis sui.rpc.v2 [BELEGT]**  
MystenLabs/sui-rust-sdk @ `aef7655b45dcf3747281456f4999542dc52f6af6` (Repo-HEAD aktuell `54f1aa2c…`; Crate `sui-rpc` v0.2.2, Apache-2.0, tonic 0.14.2, prost 0.14.1), Proto-Baum `crates/sui-rpc/vendored/proto/sui/rpc/v2/` mit 31 .proto-Dateien, jeweils `package sui.rpc.v2;`:
- `transaction_execution_service.proto` (79 Zeilen): `service TransactionExecutionService { rpc ExecuteTransaction(ExecuteTransactionRequest) returns (ExecuteTransactionResponse); rpc SimulateTransaction(SimulateTransactionRequest) returns (SimulateTransactionResponse); }`
- `subscription_service.proto` (42 Zeilen): `service SubscriptionService { rpc SubscribeCheckpoints(SubscribeCheckpointsRequest) returns (stream SubscribeCheckpointsResponse); }`
- `ledger_service.proto` (166 Zeilen): `service LedgerService { GetServiceInfo, GetObject, BatchGetObjects, GetTransaction, BatchGetTransactions, GetCheckpoint, GetEpoch, … }`
**Fazit:** `SimulateTransaction` ist eine offizielle RPC-Methode der Sui-gRPC-v2-API — nicht Projektjargon. PARALLAX baut auf einem offiziellen Protokoll auf.

**3.3 Offizielle gRPC-Dokumentation [BELEGT]**  
sui-docs @513a58e5: `content/sui/develop/accessing-data/grpc/what-is-grpc.mdx` (189 Zeilen; enthält die „JSON-RPC deprecation timeline“ und WebSocket-Deprecation) und `content/sui/develop/accessing-data/grpc/using-grpc.mdx`: grpcurl-Beispiele für `sui.rpc.v2.LedgerService/GetTransaction`, `LedgerService/GetCheckpoint`, `StateService/GetCoinInfo`, `StateService/ListOwnedObjects`, `StateService/ListDynamicFields`; Hostmuster `fullnode.<network>.sui.io` mit **Port 443**; `SubscribeCheckpoints`/`SubscribeTransactions`/`SubscribeEvents` mit `read_mask`; Subscription-Puffer 256 Items und max. 1.024 Subscriber (Referenz `crates/sui-rpc-api/src/subscription/mod.rs`); Antwort-Header `x-sui-chain` (mainnet/testnet/devnet).

**3.4 Offizielle Simulations-Entwicklung [BELEGT]**  
PR MystenLabs/sui **#28952** „implement transaction simulation for kv-rpc“ (offen, Stand 2026-12-22, Commit `ec475c4fe0ab8b39fed838e7119ed295ee3d0b48`, +9.964/−355 Zeilen): Paritätstests senden jede `TransactionExecutionService/SimulateTransaction`-Anfrage sowohl an kv-rpc (Simulation gegen BigTable am „served checkpoint“) als auch an den Fullnode des Test-Clusters und vergleichen die Antworten; der Simulations-Kern liegt in `sui-rpc-api`; Ops-Notizen (Permits, Prefetch, Snapshots, Metriken) in `crates/sui-kv-rpc/src/simulate/mod.rs`. Das ist das offizielle Muster einer Doppelausführung mit Antwortvergleich — strukturell dieselbe Methode wie PARALLAX `:9002` (ungepatchet) vs. `:9006` (Patched Control).

**3.5 Projekt-Integrationspfade [BELEGT als Quellvertrag]**  
`rust_controller/src/parallax_fork.rs` (ca. 5.100 Zeilen): Konstanten `SUI_GRPC_MAINNET_ENDPOINT = "https://fullnode.mainnet.sui.io:443"`, `SUI_GRPC_TESTNET_ENDPOINT`, `PARALLAX_VM2_GRPC_ENDPOINT = "http://127.0.0.1:9002"` (`cp=341905794`); Zeile 1183 `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints` nativ per Tonic; Zeile 3995 `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`; Zeile 3816 unsigned dry-run payment (`payment: []`); Zeile 3961 fail-closed Live-Modus (echte TCP-Probes, sonst typisierte Offline-Fehler); Zeile 1573 Netto-USD-Extraktion aus `SimulateTransaction`-`balance_changes` (unbekannte Token → None). Modulkopf dokumentiert Zero-Mock-Disziplin und „deterministic replay ONLY when explicit test fixtures or test_fixture_mode is active“.

**3.6 [PROJEKTANNAHME] Versionsclaim „1.81.0“**  
implementation_plan.md (Zeile 4631) nennt „Zwei getrennte Mainnet-sui-fork-real-Instanzen (1.81.0, Checkpoint 337017592, Chain-ID 35834a8a)“. Es existiert kein `mainnet-v1.81.0`-Tag (nächstliegend: `devnet-v1.81.0` `bf0c491c…`, `mainnet-v1.81.1` `e04cf9aa…`); crates.io-`sui` ist ein Fremdpaket (max 0.0.1); `crates/sui` ist `publish = false`. Die Versionsidentität von sui-fork-real ist **nicht** gegen einen Upstream-Tag belegt. implementation_plan.md (Zeile 3394) dokumentiert selbst: Lauf-Hashes ≠ progress.json-V13-Hash; „Wegen dirty VM-Checkout und fehlendem vollständigen Patch-/Buildmanifest ist weder der konkrete Binär-Quell-Diff noch die Gleichheit mit Desktop-HEAD belegt.“

**3.7 [GRENZE] SSOT-Drift Ports/Checkpoints**  
config/frameworks.json (vm_status): `:9002` CP 339738000 (Epoch 1296), `:9005` CP 341905794 (Epoch 1302). Heutiger PKG157-Gesamtbericht (docs/reports/2026-12-27-pkg157-architecture-and-execution-report.md): produktiv `:9002` CP 341905794 und `:9006` CP 341905796; `:9010` failed mit `checkpoint_9002=null` (kein gültiger Same-Checkpoint-Beweis). implementation_plan.md nennt zusätzlich `:9002` CP 339738000 / `:9005` CP 341905794 (Zeile 486) bzw. CP 337017592 (Zeile 4631). Ein Same-Checkpoint-Nachweis erfordert zuerst eine bereinigte SSOT-Wahrheit über Ports und Checkpoint-Stände.

**3.8 [GRENZE] Doku-Drift tonic/prost/Proto-Package**  
implementation_plan.md (Zeilen 1274, 1323) behauptet „prost Protobuf `sui.rpc.v2beta2`“ und „tonic = 0.12 / prost = 0.13 … exakt passend zur Tonic HTTP/2-gRPC-Architektur von movy-sui“. Verifiziert: Das Proto-Package heißt `sui.rpc.v2` (nicht v2beta2); Movy und sui-rpc v0.2.2 nutzen tonic 0.14.x / prost 0.14.x; rust_controller/Cargo.toml nutzt tatsächlich tonic 0.12 / prost 0.13 (Zeilen 44–46). Wire-Protokoll-kompatibel, aber die Formulierung „exakt passend“ ist versionfachlich falsch und sollte korrigiert werden.

**3.9 [BELEGT] Ops-Caveat Subscription-Stabilität**  
Issue MystenLabs/sui **#24096** (geschlossen): „Sui provided gRPC endpoint kills the subscription after 30s“ — für `SubscribeCheckpoints`-Verbindungen sind Keepalive-/Reconnect-Pflichten zu prüfen; zusätzlich die offiziellen Limits (Puffer 256, max. 1.024 Subscriber) in Ops-Regeln festschreiben.

**3.10 Referenzmuster, nicht Quelle [BELEGT]**  
github.com/ariessa/galene (Apache-2.0, HEAD `7a5664c627ed351539e1d1fee672c902db404fa4`): „A local Sui sandbox, filled with real state from any network. Forks a live network with copy-on-read state, executes transactions on a real Move VM, and adds cheatcodes …“ — ein öffentliches Vorbild für lokales Netz-Forking mit echtem Zustand; **nicht** die sui-fork-real-Buildquelle.

**3.11 Offensive Abgrenzung [BELEGT als Projektvertrag]**  
PARALLAX ist laut parallax_fork.rs-Modulkopf und PKG157-Bericht lokaler Checkpoint-Replay (RocksDB-Zustand, Loopback-Ports) mit Zero-Mock- und Fail-Closed-Regeln; Mainnet-Transaktionen = 0; E3=0. Dieser Recherche-Lauf hat keinerlei Fork oder Sui-Netzwerk kontaktiert; alle „LIVE“-Aussagen (frameworks.json vm_status: HTTP/2-Tonic-SETTINGS-Handshake 39 Bytes, HTTP/1.1 abgewiesen mit 400) stammen aus Projekt-SSOT und bleiben als Projektangaben markiert.

## 4. Sparse-Leontief / Multidim

**4.1 Projektimplementierung [BELEGT als Quellvertrag]**  
`src/sui_audit_workflow/nonlinear_graph_engine.py`, Funktion `solve_sparse_leontief_and_adjoint` (Zeile 278): dreistufige Lösung von `(I − αA) x = d` und Adjoint `(I − αA)^T y = c` per Neumann-Iteration (inkl. Erst-/Zweitordnungs-Termen, `max_iters ≥ 49`) mit 5 Fail-Closed-Guards: (1) `ρ(αA) < 1 − 1e-10`, (2) `κ∞(I − αA) ≤ 1e12`, (3) `x, y ≥ −1e-9` und endlich, (4) `‖r‖₁/‖r‖∞ ≤ 1e-9 · max(‖d‖, 1)`, (5) strikte `A[target, source]`-Orientierung. Rust-Seite: `rust_controller/src/mission_filter.rs`, `rust_controller/src/mission_filter/leontief_match.rs`, `CsrMatrixF64` (crates/graph-projection, CAP33 §33.3). Skripte: `scripts/leontief_ucb_loop.py`, `scripts/ops/run_jetson_29k_cpg_warp_leontief.py`, `scripts/ops/run_jetson_cuda_leontief_worker.py`, `scripts/ops/sync_jetson_leontief_cross_node.py`. Spezifikationskontext: docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md (Solver 1–8, u. a. Supra-DIIM-Kaskade, Eisenberg-Noe-Active-Set, Woodbury-Re-Solve nach M=16 Updates, O(h‖E‖)-Max-Plus, d_PGQ-Barriere, Sheaf-Laplacian, 8-Teilmengen-PTB-Synergie).

**4.2 Mathematische Primärquellen [BELEGT via Crossref-API, 2026-12-27]**  
- Leontief (1936): DOI `10.2307/1927837` — „Quantitative Input and Output Relations in the Economic Systems of the United States“.
- Eisenberg & Noe (2001): DOI `10.1287/mnsc.47.2.236.9835` — „Systemic Risk in Financial Systems“ (Management Science 47(2); SSRN-Vorabdruck DOI `10.2139/ssrn.173249`).
- DIIM (Lian & Haimes): DOI `10.1002/sys.20051` — „Managing the risk of terrorism to interdependent infrastructure systems through the dynamic inoperability input-output model“.
- Woodbury-Identität / Hager (1989): DOI `10.1137/1031049` — „Updating the Inverse of a Matrix“ (SIAM Review).
- Max-Plus-Algebra (Baccelli, Cohen, Olsder, Quadrat): DOI `10.2307/2583959` — „Synchronization and Linearity: An Algebra for Discrete Event Systems“.
Die Guard-Logik des Projekts (Spektralradius- und Residuumsschranken, Nichtnegativität, periodischer exakter Re-Solve nach Woodbury-Updates) ist mit dieser Literatur konsistent; „Supra-DIIM“ (3-Layer-Supra-Adjazenz) ist eine projektspezifische Erweiterung über der kanonischen DIIM-Quelle.

**4.3 Offizielle Bibliotheksdokumentation [BELEGT]**  
SciPy `scipy.sparse.linalg.spsolve` — docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.spsolve.html (HTTP 200, „SciPy v1.18.0 Manual“) als offizielle Referenz dünnbesetzter Direktlösung; NVIDIA cuSPARSE — docs.nvidia.com/cuda/cusparse/ (HTTP 200, „cuSPARSE 13.5 documentation“, CSR/COO-Formate) für den Jetson-FP64-Pfad (CUDA 13.2 im Projekt). [GRENZE] Für den Banzhaf-Wert (CAP34 Solver 8) wurde in diesem Lauf keine Online-Primärquelle abgerufen; er bleibt als Standard-Kooperative-Spieltheorie referenziert.

**4.4 „Multidim“ — Begriffsklärung [BELEGT als Projektdokument, Bewertung PROJEKTANNAHME]**  
„Multidim“ fasst die „Multi-Dimensional Entangled Zero-Day Discovery“ zusammen: `docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md` (v1.0.0, 2026-10-30) beschreibt 4 Dimensionen — Composability (Inter-Protokoll-PTB), Phasenverschiebung/Orakel-Skew (Δτ = τ_Pyth − τ_Supra ∈ [0, 60s]), Zeit-Horizont/Akkumulation (Rundungs-Verdampfung) und SMT-Variablendynamik — und **behauptet** „24 verifizierte Befunde“ mit „Gesamtrisiko $360.786.550,50 USD (TVL)“ sowie Einzelbefunde wie `JOB-TRUE-013-APM-TEMPORAL-STARVATION-FREEZE` ($150 Mio.) mit Verweisen auf `external_frameworks/sui-lending-protocol/contracts/…`. Zugehöriger Code: `nonlinear_graph_engine.py:2279` („Cellular Sheaf Laplacian inconsistency detector over multi-dimensional protocol/module fibers“) und `scripts/_archive_202611/add_multidimensional_zero_days_to_neo4j.py` (`multidim_findings`) — **archiviert**.

**4.5 Bewertung der Multidim-Claims [PROJEKTANNAHME/GRENZE]**  
Diesen Zahlen stehen projektinterne Gegenbelege gegenüber: CAP34 §34.2 führt die Altdatei `ALL_56_VERIFIED_FINDINGS.json` als gesperrt; der heutige PKG157-Gesamtbericht hält E2=0, E3=0, full_loop_accepted=false fest und listet fehlende Pflicht-Artefakte (N3); config/frameworks.json führt mehrere Verifier mit Fail-Closed-/Unresolved-Status. Das Neo4j-Import-Skript liegt im Archivordner. **Daher sind die „24 verifizierten Zero-Days“ und die $360,79-Mio.-TVL-Summe als unbelegte Projektannahmen zu behandeln; daraus dürfen keine Schwachstellen- oder Reward-Behauptungen gegenüber Dritten abgeleitet werden.** Die 4-Dimensionen-Suche selbst ist als implementierter Suchraum (Code, CAP34) belegt — nicht als E2/E3-verifizierte Finding-Maschine.

## 5. Defensive Bug-Bounty-Methoden

**5.1 Offizieller Sui-Kanal [BELEGT]**  
`SECURITY.md` @ MystenLabs/sui mainnet-v1.85.2 (`e3621877…`, 176 Zeilen, Pfad `SECURITY.md`): Das Sui-Bug-Bounty-Programm läuft in Partnerschaft mit **HackenProof** (hackenproof.com/programs/sui-protocol). Reports **nur** über das HackenProof-Dashboard; ausdrücklich „DO NOT report a security issue using GitHub, email, or Discord“. Bestätigung innerhalb 48 h (Critical) bzw. 96 h (übrige). `security@sui.io` nur für Out-of-Scope-Themen. Zitat: „All bug reports must come with a **runnable testnet** Proof-of-Concept with an end-effect impacting an asset-in-scope in order to be considered for a reward. You do not need to have a fix in order to submit a report or receive a bounty.“ Teilnahme bindet an sui.io/terms und sui.io/policy.

**5.2 [BELEGT-negativ] Immunefi**  
`https://immunefi.com/bug-bounty/sui/` antwortet HTTP 404 (2026-12-27): Das Sui-Programm läuft dort nicht. Die HackenProof-Programmseite selbst ist Cloudflare-geschützt („Attention Required!“) — maschineller Inhaltsabruf blockiert; SECURITY.md ist der zitierfähige Primärbeleg für Programm-Regeln.

**5.3 Methodik-Quellen [BELEGT]**  
OWASP Web Security Testing Guide: owasp.org/www-project-web-security-testing-guide/ (Titel verifiziert „OWASP Web Security Testing Guide | OWASP Foundation“). OWASP Bug Bounty Testing: owasp.org/www-project-bug-bounty-testing (HTTP 308 → kanonische URL ohne Slash; Seitentitel wird clientseitig generisch gerendert — Inhaltsverifikation eingeschränkt).

**5.4 Offizielles Verifikationsmuster [BELEGT]**  
PR #28952 (Abschnitt 3.4) demonstriert den defensiven Goldstandard: dieselbe `SimulateTransaction`-Anfrage an zwei unabhängige Ausführungsorte (kv-rpc und Fullnode) stellen und Antworten vergleichen — exakt das Muster, das PARALLAX mit `:9002` (ungepatchet) vs. `:9006` (Patched Control) nachbildet. Entscheidender Unterschied für Belohnungen: Die Sui Foundation verlangt einen **testnet-lauffähigen** PoC; lokaler Fork-Replay mit Mainnet-Checkpoint-Daten genügt dafür nicht.

**5.5 Defensiver Methodikkatalog für das Projekt (abgeleitet aus 5.1–5.4)**  
1. Scope-Check gegen die offiziellen „Assets in scope“ vor jeder Meldung.  
2. Reproduktion auf **Testnet** (nicht Mainnet, nicht nur lokaler Fork) — der in config/frameworks.json vorgesehene „Azure: Devnet-Fork (E2)“-Kanal ist der richtige Ort dafür.  
3. End-Effekt auf ein Asset belegen (Wertfluss/Balance-Änderung), nicht nur Abort/Crash.  
4. Keine Reward-Aussagen ohne testnet-runnable PoC; keine Zero-Day-Kommunikation ohne E2/E3-Receipts (Multidim-Zahlen intern halten).  
5. Meldung ausschließlich über das HackenProof-Dashboard; Safe Harbor über sui.io/terms.  
6. Projekt-interne Grenzen bleiben unverändert: E3=0, keine Mainnet-Transaktionen, keine offensive Live-Ausführung, keine Exploit-Reproduktion.

## 6. Architektur- und Integrationsentscheidungen (verwertbar)

1. **Movy-Pin beibehalten:** Upstream-HEAD == Tag v0.0.4 == Projektpin `5f95c158`; das Patch-Bundle-Verfahren (pinned_upstream_revision_plus_sovereign_patch_digest, 31 Dateien, SHA `97057af7…`, Manifest `config/_movy_patch_bundle.manifest`) ist nachvollziehbar und sollte unverändert bleiben. Upstream ist seit 2026-08-16 inaktiv → Pflege liegt beim Projekt; bei Reaktivisierung Upstream-Diff evaluieren, bevor Patches neu basieren.
2. **sui-fork-real-Provenienz schließen (zentraler E3-Blocker):** Keinen „1.81.0“-Claim weitertragen; stattdessen Build auf einen existierenden Tag pinnen (z. B. `mainnet-v1.86.1` = `a303423c…` oder `devnet-v1.81.0` = `bf0c491c…`), Build-Manifest mit Binär-SHA-256-Abgleich erstellen und den Quellbaum hashbar im Repo/Artefakt-Store ablegen. Ohne das bleibt jeder E3-/Same-Checkpoint-Nachweis strukturell angreifbar.
3. **SSOT-Checkpoint-Wahrheit bereinigen:** Eine verbindliche Tabelle Ports↔Checkpoints↔Rollen (:9002/:9005/:9006/:9010) aus den Live-Readbacks ableiten; die widersprüchlichen Angaben in config/frameworks.json, implementation_plan.md und dem PKG157-Bericht auflösen, bevor der nächste Patched-Control-Vergleich abgenommen wird.
4. **gRPC-Stack offiziell ausrichten:** Proto-Realität ist `sui.rpc.v2` (31 vendored .proto in sui-rust-sdk; sui-rpc v0.2.2, tonic 0.14.2/prost 0.14.1). Doku-Korrektur: „sui.rpc.v2beta2“ und „tonic 0.12 exakt passend zu movy“ streichen; die tatsächliche rust_controller-Version (tonic 0.12/prost 0.13) als eigenständige, wire-kompatible Wahl dokumentieren. SubscribeCheckpoints-Ops: 30s-Kill (Issue #24096) plus offizielle Limits (Puffer 256, 1.024 Subscriber) in Regeln festschreiben.
5. **JSON-RPC-Deprecation als Bestätigung lesen:** Die offizielle Doku führt die JSON-RPC-/WebSocket-Deaktivierungs-Timeline; die reine Tonic-gRPC-Architektur von PARALLAX und Movy ist upstream-konform. Verbleibende reqwest/JSON-Fallbacks weiter abbauen.
6. **Bug-Bounty-Readiness aufbauen:** Für Sui-Foundation-Meldungen einen testnet-runnable PoC-Kanal etablieren (Devnet-Fork); PARALLAX-Receipts nur als interne E2-Evidenz führen. Multidim-$-Zahlen nicht extern kommunizieren.
7. **Leontief-Guards und Budgets beibehalten:** Die 5 numerischen Guards, das Neumann-Budget (`max_iters ≥ 49`) und der Woodbury-Re-Solve nach ≤16 Updates sind literaturkonform (Eisenberg-Noe benötigt ρ(A)<1; Hager 1989 für Residuumskontrolle); Jetson-FP64-Pfad bleibt an cuSPARSE (13.5) gebunden.
8. **Lizenz-Hygiene Movy:** GPL-2.0-only-Deklaration ohne Lizenztext im Upstream dokumentieren; Patch-Bundle + Herkunftsnotiz offengehalten halten; bei Binär-Weitergabe Quelloffenlegung sicherstellen.
9. **CLI-Flag-Vereinheitlichung:** `--offline`-Nutzung an 1.69.1 vom 1.85.2-Katalog (forbidden) trennen und pro gepinnter CLI-Version gegen die offizielle Doku validieren; mittelfristig auf eine Sui-CLI-Version konsolidieren.

## 7. Grenzen und offene Punkte

- **sui-fork-real:** Build-Quelle ungeklärt (source=null), Version nicht tag-belegt, Binär-Hash-Manifestabgleich offen — projektseitig zu schließen (Entscheidung 2).
- **SSOT-Drift:** Ports/Checkpoints widersprüchlich zwischen frameworks.json, implementation_plan.md und dem heutigen PKG157-Bericht (Abschnitt 3.7).
- **Abrufbarrieren:** docs.movy.rs DNS-tot; dl.acm.org (MoveScan-DOI) HTTP 403; hackenproof.com Cloudflare-Block; OWASP-Bug-Bounty-Seite clientseitig gerendert (Titel generisch).
- **Nicht online verifiziert:** Banzhaf-Primärquelle; die TVL-/Finding-Zahlen aus docs/23 (bewusst als Projektannahme klassifiziert).
- **Keine Laufzeitprüfung:** In diesem Lauf wurden keine VMs, Forks, DBs oder Graphen kontaktiert; alle Live-Aussagen stammen aus Projekt-SSOT-Dateien und sind als solche markiert (E2/E3-Status unverändert).
- **GitHub-Suche eingeschränkt:** Repo-Suche nach „sui-fork-real“ deckt Namenskollisionen ab, kann aber nicht ausschließen, dass die Build-Quelle in einem privaten/unbenannten Repo liegt — genau deshalb bleibt die Provenienz-Forderung bestehen.

## 8. Quellenverzeichnis (alle Abrufe 2026-12-27)

| # | Quelle | Commit/Version | Geprüfter Pfad/Endpunkt | Status |
|---|---|---|---|---|
| 1 | github.com/MystenLabs/sui | mainnet-v1.85.2 = e36218779b8cae73cd5cd3bb07d7eef899385fa1 | crates/sui/Cargo.toml; crates/sui/src/ (Contents-API); SECURITY.md (176 Zeilen) | OK |
| 2 | github.com/MystenLabs/sui (Refs) | HEAD d2d28392…; mainnet-v1.86.1 a303423c…; devnet-v1.81.0 bf0c491c…; u. a. | git ls-remote (Tags/Heads) | OK |
| 3 | github.com/MystenLabs/sui-rust-sdk | aef7655b45dcf3747281456f4999542dc52f6af6 (HEAD 54f1aa2c…) | crates/sui-rpc/Cargo.toml (sui-rpc 0.2.2); crates/sui-rpc/vendored/proto/sui/rpc/v2/{transaction_execution_service,subscription_service,ledger_service}.proto | OK |
| 4 | github.com/BitsLabSec/movy | 5f95c158aae470b9ffd90187a1d8ae4ad9040ae6 = v0.0.4 = HEAD | Cargo.toml; Readme.md; crates/ (10); crates/movy/src/sui/mod.rs; crates/movy/src/analysis/mod.rs; crates/movy-sui/src/rpc/grpc.rs; crates/movy-sui/Cargo.toml; LICENSE* (404) | OK |
| 5 | github.com/wtdcode/sui | Branch v1.65.2-fuzz = 123bec1250e7fd8e7ced21110af7c0e64ec08eb6 | refs/heads/v1.65.2-fuzz (ls-remote) | OK |
| 6 | github.com/MystenLabs/sui-docs | 513a58e516f94eb63195d3d9ff6c31eff2c70ef9 | content/sui/references/cli.mdx; content/sui/references/cli/move.mdx; content/sui/develop/accessing-data/grpc/{what-is-grpc,using-grpc}.mdx | OK |
| 7 | github.com/MystenLabs/sui PR #28952 | ec475c4fe0ab8b39fed838e7119ed295ee3d0b48 | crates/sui-kv-rpc/src/simulate/mod.rs; crates/sui-indexer-alt-e2e-tests/tests/kv_rpc_simulate_transaction_parity_tests.rs (Diff via Gateway) | gelesen |
| 8 | github.com/MystenLabs/sui Issues #24096, #21979 | geschlossen/offen | Titel/Metadaten via Gateway-Suche | gelesen |
| 9 | api.crossref.org | DOIs 10.2307/1927837; 10.1287/mnsc.47.2.236.9835; 10.2139/ssrn.173249; 10.1002/sys.20051; 10.1137/1031049; 10.2307/2583959 | /works?query.bibliographic=… | OK |
| 10 | docs.scipy.org | SciPy v1.18.0 | /doc/scipy/reference/generated/scipy.sparse.linalg.spsolve.html | HTTP 200 |
| 11 | docs.nvidia.com | cuSPARSE 13.5 | /cuda/cusparse/ | HTTP 200 |
| 12 | owasp.org | WSTG; Bug Bounty Testing | /www-project-web-security-testing-guide/; /www-project-bug-bounty-testing | 200/308 |
| 13 | github.com/ariessa/galene | HEAD 7a5664c627ed351539e1d1fee672c902db404fa4 | ls-remote + Repo-Metadaten (Beschreibung) | OK |
| 14 | github.com/bluealloy/revm | HEAD 61eb0f231227db0a89f9cd2cd976cc372b6e94d1 | ls-remote | OK |
| 15 | github.com/abortfuzz/belobog | HEAD 33033478cd21704bcf6d13821ff21c0bd25f26f4 | ls-remote | OK |
| 16 | github.com/AFLplusplus/LibAFL | HEAD 4bba94591f682c4e8588b0b7fd82b8f5a9ed9df0 | ls-remote | OK |
| 17 | immunefi.com | – | /bug-bounty/sui/ | HTTP 404 (Negativbefund) |
| 18 | hackenproof.com | – | /programs/sui-protocol | Cloudflare-Block (Existenz via SECURITY.md belegt) |
| 19 | crates.io | sui (Fremdpaket, max 0.0.1) | /api/v1/crates/sui | OK |

**Lokale Projektbelege (gelesene Pfade):** config/frameworks.json (movy-, sui-prover-, parallax-, sui-move-lint-, ityfuzz-Einträge); schemas/framework_capabilities_catalog.json (movy 0.0.4, sui-cli 1.85.2); implementation_plan.md (Zeilen 284, 486, 1274, 1319/1323, 3394, 4219, 4631, 5326); docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md; docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md; docs/reports/2026-12-24-pkg148-framework-function-map.md; docs/reports/2026-12-26-pkg157-live-gaps-and-architecture-handoff.md; docs/reports/2026-12-27-pkg157-architecture-and-execution-report.md; docs/reports/2026-12-27-pkg157-ci-followup.md; rust_controller/src/parallax_fork.rs; rust_controller/src/vm_execution_bridge.rs (Verweise); rust_controller/Cargo.toml (tonic/prost); src/sui_audit_workflow/nonlinear_graph_engine.py (L278, L2279); docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md; scripts/_archive_202611/add_multidimensional_zero_days_to_neo4j.py; external_frameworks/movy/{Cargo.toml,Readme.md}; patches/{movy_v13_intree.patch,knowdit_smitkg.patch} (Existenz).

## 9. Was dieser Lauf nicht tat

- Keine Code- oder Teständerung; einzige Schreibaktion ist diese Berichtsdatei `docs/reports/2026-12-27-sui-framework-research.md`.
- Kein Zugriff auf Projekt-Datenbanken/Graphen (Neo4j, Kuzu, Sophia, Cognee, Ladybug u. a.), keine VM-, Gateway-, Credential- oder ACL-Änderung, kein Swarm-Kill, keine Mainnet-Transaktion, keine Fork-/Service-Kontaktierung.
- Keine Ausführung von Movy, sui-fork-real oder PARALLAX; keine offensive Live-Ausführung; keine Reward-Beantragung oder -Behauptung.
- E2=0, E3=0, full_loop_accepted=false; F-27/F-28 (28 lokale Crates + `pub mod monitor;`) unangetastet.
