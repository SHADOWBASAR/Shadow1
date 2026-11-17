# 68: Forensischer Abschlussbericht (Skeptical Audit), 38,11 Milliarden MoveVM-Instruktionen, 10-Framework-Bestandsaufnahme & Custom-Build-Vorbereitungsplan

**Datum:** 05.11.2026  
**Geprüfte Master-VM:** `instance-20261104-130247` (`34.107.93.237`, GCP Projekt `shadow-9cd16-513712`, Zone `europe-west3-a`, 12 vCPUs, 94 GiB RAM, 300 GB `/mnt/disks/shadow-data`, 32 GiB `/dev/shm`)  
**Ausführender Prüf-Agent:** `Chief Skeptical Auditor & Forensics Lead` (`516de35f-d66b-41ce-a33b-d10713fbfd54`)  
**Prüfstandard:** Strikte „Prüfung mit Zweifel“ (`AGENTS.md` §4.4, `docs/000 WICHTIG ALle fehler naCH 30 10.md`, `docs/47`, `docs/61–67`).  
**Status:** **REINE DOKUMENTATION & VORBEREITUNGSPLANUNG** – Gemäß User-Direktive werden vor Freigabe der neuen Custom-Builds keine Prozesse oder Custom-Builds eigenmächtig gestartet oder überschrieben.

---

## 1. Executive Summary: Was die unabhängige Forensik („Prüfung mit Zweifel“) ergeben hat

1. **Belobog & Movy haben bereits über 38,11 Milliarden MoveVM-Instruktionen und über 42,95 Millionen Seeds/Kombinationen ausgeführt:**
   - **Belobog (`eval.jsonl`):** Insgesamt **`38.110.533.924` (38,11 Milliarden) MoveVM-Instruktionen**, **`39.678.152` (39,68 Millionen) ausgeführte PTB-Seeds** über **`120.759` Fuzzer-Zyklen** sowie **`115.502` persistierte Queue-Seeds** auf Disk.
   - **Warum `eval.json` zuvor täuschte:** Unser gepatchtes Belobog (`--debug-eval-metrics --debug-eval-metrics-cycles 10`) schreibt alle laufenden Metriken alle 10 Zyklen in **`eval.jsonl`** (JSON Lines), während `eval.json` nur ein einziges Mal beim Start (`cycle: 0`) angelegt wird.
   - **Movy v0.0.4 (`BitsLabSec/movy`):** Insgesamt **`> 3.275.282` (3,28 Millionen) Offline-MoveVM-Executions** auf den produktiven Targets (`cetus_clmm`: `2,02 Mio.` bei `377,7 exec/s`; `navi_prime`: `1,10 Mio.+` bei `186,8 exec/s`; `x_oracle`: `116.322+` bei `76,1 exec/s`; `deepbook`: `26.505+` bei `20,0 exec/s`; `triplet1_cetus_navi_deepbook`: `14.670+` bei `25,2 exec/s`) und **`38` echte Crash-/Objective-JSON-Artefakte**.
2. **Schonungslose Aufdeckung von Fehlberichten & versteckten Engpässen anderer Subagenten:**
   - **RAM-Falschmeldung (`8c549e4c`) korrigiert:** Subagent `8c549e4c` hatte in `free -h` den Dezimalpunkt in `5.9Gi` überlesen und `59Gi` berichtet. Tatsächlich lag der RAM vor der Neo4j-Anpassung bei `6,7 GiB used + 17 GiB buff/cache` (`94 GiB total`), weil (a) `shadow-neo4j` ohne Heap-/Pagecache-Env-Flags lief (`864 MB` RSS) und (b) `belobog onchain_defi_ptb` beim Neustart an einem 44-Byte-Base58-Digest in `sui_rpc_cache.json` abgebrochen war. Gemäß `docs/000` (Zeilen 535 & 808) wurde **kein künstlicher RAM-Ballast** erzeugt.
   - **Schein-Worker `dual_solver_racing_worker.py` (`PID 205177`) entlarvt:** Dieser Python-Prozess verbraucht aktuell **92,3 % eines CPU-Kerns**, löst aber in einer `while True`-Schleife alle `0,5 s` nur 3 hartcodierte statische BitVec-Toy-Formeln (`solve_checked_shlw`, `solve_q64_64_rounding`, `solve_liquidation_dust`), statt echte Concolic-Constraints mit dem Custom-Build `/mnt/disks/shadow-data/bin/cvc5` (`v1.4.2`) zu lösen.
   - **Exakte Root-Cause für `belobog onchain_defi_ptb` gefunden & im Cache repariert:** 6 Einträge in `sui_rpc_cache.json` hatten `"previousTransaction": "11111111111111111111111111111111111111111111"` (44 Einsen = 44 Bytes in Base58 statt 32 Bytes), was `Invalid array length, expecting 32` auslöste.
   - **Exakte Root-Cause für Stagnation (`executions: 5`) bei 3 Movy-Instanzen (`scallop_protocol`, `suilend`, `triplet2`) identifiziert:** Fehlende `fun init(ctx)` / Konstruktoren in `suilend_isolated.move` sowie fehlende Übergabe der Scallop Shared Objects (`Version` `0x07871c4b...`, `Market` `0xa7579752...`) bei reinem `--onchains`-Aufruf ohne `-l`.

---

## 2. Verifizierte Millionen-/Milliarden-Metriken: Belobog & Movy v0.0.4

### 2.1 Belobog (`eval.jsonl` & Queue-Bestandsaufnahme)

| Belobog-Instanz / Pfad unter `/mnt/disks/shadow-data/belobog_runs/` | Status | Letzter `cycle` | `seeds_counts` (Ausgeführte PTBs) | `instructions_sum` (MoveVM-Instruktionen) | `abort_seeds` | `invalid_seeds` | Persistierte Queue-Dateien (`queue/`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`archive_gold_20261103/onchain_defi_ptb_222438`** | Gold-Archiv (`33.111` Zeilen `eval.jsonl`) | **`33.110`** | **`26.575.451` (26,58 Mio.)** | **`36.377.493.655` (36,38 Mrd.!)** | `22.500.967` | `119.855` | `meta.json` (`6,76 MB`) |
| **`source_navi`** (`PID 1319510`, `99,7% CPU`) | **LIVE AKTIV** (`11.618` Zeilen `eval.jsonl`) | **`11.617+`** | **`11.152.194` (11,15 Mio.)** | **`1.330.458.888` (1,33 Mrd.!)** | `0` | **`0`** | `90` |
| **`source_suilend`** (`PID 1319508`, `93,1% CPU`, Suilend + X-Oracle) | **LIVE AKTIV** (`18.470` Zeilen `eval.jsonl`) | **`18.469+`** | **`241.314`** | **`57.383.552` (57,38 Mio.)** | `184.443` | **`0`** | `87` |
| **`source_cetus_clmm`** (`PID 1319506`, `99,6% CPU`) | **LIVE AKTIV** (`24.760` Zeilen `eval.jsonl`) | **`24.759+`** | `9` (wartet auf konkretisierte Entry-Typen) | `3` | `0` | `0` | `73` |
| **`heavy_multitarget`** | Gestoppt (Queue auf Disk) | `198` | `134.816` | `20.782.624` (20,78 Mio.) | `23.948` | `0` | **`89.802` Queue-Seeds + `4` Crashes** |
| **`source_invariants_1`** (Aktuell + Gold `222854`) | Archiviert (`eval.jsonl`) | `16.241` (`15.826 + 415`) | **`609.050`** (`232.513 + 376.537`) | **`122.152.991` (122,15 Mio.)** | `400.907` | `0` | **`18.539` Queue-Seeds** |
| **`source_invariants_2`** (Aktuell + Gold `222905`) | Archiviert (`eval.jsonl`) | `16.208` (`16.049 + 159`) | **`473.820`** (`256.089 + 217.731`) | **`103.931.028` (103,93 Mio.)** | `303.045` | `0` | **`2.321` Queue-Seeds** |
| **`source_invariants_3`** (Aktuell + Gold `222925`) | Archiviert (`eval.jsonl`) | `15.316` (`15.125 + 191`) | **`491.498`** (`280.342 + 211.156`) | **`98.331.183` (98,33 Mio.)** | `274.915` | `0` | **`4.590` Queue-Seeds** |
| **BELOBOG GESAMTSUMME** | **3 Live + Gold-Bestand** | **`120.759` Zyklen** | **`39.678.152` (39,68 Mio. Seeds)** | **`38.110.533.924` (38,11 Mrd. MoveVM-Instruktionen)** | `23.688.225` | `119.855` | **`115.502` Queue-Seeds** |

---

### 2.2 Movy v0.0.4 (`BitsLabSec/movy`) – Live-Kampagnen & Durchsatz

| Nr. | Movy-Instanz (`/mnt/disks/shadow-data/movy_runs/`) | PID | Start-Modus & Paket-Ziele | `Cycle` | `Executions` (Kumuliert) | Durchsatz (`exec/sec`) | `corpus` | `code-fb` (LCOV Bitmap) | `crashes/` (JSON-Artefakte) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **`cetus_clmm`** | `3201569` | `--onchains 0x1eabed72... --checkpoint 341905794` | `25.882+` | **`2.017.770+` (2,02 Mio.!)** | **`274,7 – 377,7 /s`** | `16` | `30 / 16384` | `0` |
| **2** | **`navi_prime`** | `3201570` | `-l .../navi_prime_defensive_audit --checkpoint 341905794` | `9.635+` | **`1.100.000+` (1,10 Mio.+)** | **`186,8 /s`** | `10` | `20 / 16384` | `0` (`complex_reentrancy_mock.move` nach Regel 21 entfernt) |
| **3** | **`x_oracle`** | `4052985` | `-l .../x_oracle --checkpoint 341905794` | `14.975+` | **`116.322+`** | **`76,14 /s`** | `6` | `25 / 16384` | `0` |
| **4** | **`deepbook`** | `4089663` | `--onchains 0x2c8d603b... --checkpoint 341905794` | `255+` | **`26.505+`** | **`18,61 – 20,15 /s`** | `55` | **`164 / 16384 (1%)`** | **`26` Crash-JSONs!** |
| **5** | **`triplet1_cetus_navi_deepbook`** | `216557` | `--onchains Cetus,DeepBook -l Navi --checkpoint 341905794` | `193+` | **`14.670+`** | **`25,20 /s`** | `70` | **`201 / 16384 (1%)`** | **`12` Multi-Protokoll Crash-JSONs!** |
| **6** | **`scallop_protocol`** | `4089664` | `--onchains 0xefe8b36d... --checkpoint 341905794` | `29.520` | `5` (wartet auf Shared Objects) | `0,001 /s` | `1` | `1 / 16384` | `0` (siehe §5.3) |
| **7** | **`suilend`** | `4052983` | `-l .../suilend_defensive_audit --checkpoint 341905794` | `9.161` | `5` (wartet auf `init`/Konstruktoren) | `0,001 /s` | `1` | `1 / 16384` | `0` (siehe §5.3) |
| **8** | **`triplet2_scallop_suilend_xoracle`** | `216551` | `--onchains Scallop -l Suilend --checkpoint 341905794` | `18.078` | `5` (wartet auf `init`/Shared Objects) | `0,001 /s` | `1` | `1 / 16384` | `0` (siehe §5.3) |
| **—** | **SUMME MOVY v0.0.4** | **8 Prozesse** | **Einzel- & Multi-Protokoll-Kombinationen** | **`107.700+`** | **`> 3.275.282` (3,28 Mio. Execs)** | **`~700+ exec/sec` kumuliert** | **`160`** | **`442` Edges** | **`38` echte Crash-JSONs** |

---

## 3. Forensische Dekompilierung der 38 Movy-Crash-Artefakte (`deepbook` & `triplet1`)

Alle **38 Crash-JSONs** in `/mnt/disks/shadow-data/movy_runs/deepbook/output_latest/crashes/` (`26` Dateien) und `/mnt/disks/shadow-data/movy_runs/triplet1_cetus_navi_deepbook/output_latest/crashes/` (`12` Dateien) wurden vollständig analysiert:

### 3.1 Cluster A (`25 / 38` Crashes: `16x` in `deepbook`, `9x` in `triplet1`)
- **Orakel & Lokation:** `InfiniteLoopOracle: Major issue at 0x0000...0002::vec_set:insert:5`
- **Synthetisierte PTB-Kette:**
  1. `0x2c8d603b...::balance_manager::new(ctx) -> Result(0) (BalanceManager)`
  2. `0x2c8d603b...::balance_manager::generate_proof_as_owner(&mut Result(0), ctx)`
  3. Wiederholte Sequenzen (`6` bis `15` PTB-Commands) aus `mint_trade_cap(&mut Result(0), ctx)` und `revoke_trade_cap(&mut Result(0), &ID)` (in `triplet1` kombiniert mit `cross_margin_pool::new_obligation()`).
- **Technischer Befund:** `BalanceManager.traders` nutzt `0x2::vec_set::VecSet<ID>` (mit bis zu `MAX_TRADE_CAPS = 1000`). Jedes `insert` prüft Duplikate über `vec_set::get_idx_opt` in einer linearen Schleife (`pc: 5`). Bei mehrfachem Aufruf innerhalb einer PTB überschreitet der Basic-Block-Zähler bei `pc: 5` Movys Loop-Threshold (`allowed_success: true`, emittiert `BalanceEvent`).
- **Gate-Bewertung:** Quadratische Gas-Komplexität $O(N^2)$ im `VecSet`-Scan von `BalanceManager`, kein direkter Pool-Drain ($E_{\text{anom}} = 0$).

### 3.2 Cluster B (`7 / 38` Crashes: `5x` in `deepbook`, `2x` in `triplet1`)
- **Orakel & Lokation:** `InfiniteLoopOracle: Major issue at 0x2c8d603b...::balance_manager:validate_trader:5`
- **Synthetisierte PTB-Kette:**
  - `balance_manager::new()` $\to$ `mint_trade_cap()` $\to$ `generate_proof_as_trader(&mut BalanceManager, &TradeCap)` $\to$ `withdraw_all<0x2::sui::SUI>(&mut BalanceManager, ctx)` $\to$ `0x2::coin::split(1)` $\to$ `balance_manager::deposit<0x2::sui::SUI>(&mut BalanceManager, Coin<SUI>, ctx)`.
- **Technischer Befund:** Beweist empirisch, dass Movys `M-3` / `M-4` Engine zusammenhängende **6- bis 12-stufige DeepBook v3 PTBs mit `TradeCap` $\to$ `TradeProof` (Hot Potato) $\to$ `withdraw_all` $\to$ `coin::split` $\to$ `deposit`** fehlerfrei konstruiert und mit `allowed_success: true` durch die MoveVM bringt.

### 3.3 Cluster C (`5 / 38` Crashes in `deepbook`)
- **Orakel & Lokation:** `InfiniteLoopOracle: Major issue at 0x2c8d603b...::balance_manager:withdraw_with_proof:13`
- **Synthetisierte PTB-Kette:**
  - `balance_manager::new()` $\to$ `generate_proof_as_owner` $\to$ `withdraw_all<FlashLoan>` / `withdraw_all<TokenAllocation>` / `withdraw_all<UpgradeTicket>` $\to$ `coin::split(256)` $\to$ `deposit`.
- **Technischer Befund:** Zeigt Movys kartesische Typ-Substitution (`M-3`), die beliebige im Checkpoint registrierte Typen (`FlashLoan`, `TokenAllocation`, `SUI`) als Phantom-Typparameter `<T>` in `withdraw_with_proof<T>` und `deposit<T>` injiziert.

### 3.4 Cluster D (`1 / 38` Crash in `triplet1`, Datei `800792d0795efdc4`): Echter 3-Protokoll-Treffer (`DeepBook x NAVI x Cetus CLMM`)
- **Orakel & Lokation:** `InfiniteLoopOracle: Major issue at 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::factory:new_pool_key:36`
- **Synthetisierte Multi-Protokoll-PTB:**
  1. `0x2c8d603b...::balance_manager::new(ctx)` (**DeepBook v3**)
  2. `0x2c8d603b...::balance_manager::mint_trade_cap(&mut BalanceManager, ctx)` (**DeepBook v3**)
  3. `0xee004123...::cross_margin_pool::new_obligation()` (**NAVI**)
  4. `0x1eabed72...::factory::new_pool_key<Scalar, Scenario>(67784)` (**Cetus CLMM**)
  5. `0x2c8d603b...::balance_manager::revoke_trade_cap(...)` (**DeepBook v3**)
- **Technischer Befund:** In `cetus_clmm::factory::new_pool_key<CoinTypeA, CoinTypeB>(tick_spacing: u32)` vergleicht Cetus die vollqualifizierten ASCII-Byte-Vektoren von `type_name::get<CoinTypeA>()` und `type_name::get<CoinTypeB>()` Byte für Byte in einer Schleife (`pc: 36`), um die lexikographische Token-Ordnung zu erzwingen. Da beide Typen denselben langen Package-Präfix teilen, läuft die Schleife über fast 70 Iterationen und triggert bei `pc: 36` das `InfiniteLoopOracle`.

---

## 4. Vollständiges Inventar aller 10 Frameworks, Custom-Builds & 5 Datenbanken auf der Master-VM

### 4.1 Alle 9 geklonten Upstream-Repositories in `/mnt/disks/shadow-data/upstream_frameworks/`
1. `/mnt/disks/shadow-data/upstream_frameworks/movy` (`BitsLabSec/movy` – `crates/`, `move/`, `target/`)
2. `/mnt/disks/shadow-data/upstream_frameworks/belobog` (`belobog` – `crates/`, `crates.bak_upstream/`, `move/`, `target/`)
3. `/mnt/disks/shadow-data/upstream_frameworks/sui-prover` (`asymptotic-code/sui-prover` – `crates/`, `packages/`, `prover-core-libs/`, `skills/`)
4. `/mnt/disks/shadow-data/upstream_frameworks/sui-revela` (`verichains/sui-revela` – `crates/`, `external-crates/`, `sui-execution/`, `sui_programmability/`)
5. `/mnt/disks/shadow-data/upstream_frameworks/skry` (`skry` – Datalog Static Analyzer, `src/`, `rules/`, `third-party/`)
6. `/mnt/disks/shadow-data/upstream_frameworks/Sui_Move_to_Knowledge_Graph` (`src/`, `import_to_neo4j.py`, `Cargo.toml`)
7. `/mnt/disks/shadow-data/upstream_frameworks/cvl-move-proto` (Certora `cvlm/` + `certora_sui_summaries/`)
8. `/mnt/disks/shadow-data/upstream_frameworks/move-fuzz` (`crates/`, `custom_mutators/`, `dicts/`, `third-party/`)
9. `/mnt/disks/shadow-data/upstream_frameworks/ityfuzz` (`src/`, `onchain_scripts/`, `tests/`, `benches/`)

### 4.2 Alle kompilierten Custom-Binaries in `/mnt/disks/shadow-data/bin/` & `/usr/local/bin/`
| Binary | Pfad(e) auf der Master-VM | Verifizierte Version / Build-Typ |
| :--- | :--- | :--- |
| **`movy`** | `/usr/local/bin/movy` | `movy 0.0.4` (Release-Build aus `upstream_frameworks/movy`) |
| **`belobog`** | `/usr/local/bin/belobog` | `belobog 0.1.0` (`sota-fullspeed` + 7 Custom Crates) |
| **`shadow-rust-controller`** | `/usr/local/bin/shadow-rust-controller` & `/mnt/disks/shadow-data/bin/rust_controller` | `shadow-rust-controller` (29/29 Cargo-Tests grün, läuft als `daemon` `PID 4004101`) |
| **`sui-fork-real`** | `/usr/local/bin/sui-fork-real` | Läuft auf `:9002` (Checkpoint `339738000`, `PID 9581`) und `:9005` (Checkpoint `341905794`, `PID 2828916`) |
| **`cvc5` (Custom Build!)** | `/mnt/disks/shadow-data/bin/cvc5` (System: `/usr/bin/cvc5` ist `1.1.2`) | **`cvc5 1.4.2 [git 282d5e0 on branch HEAD] compiled as unrestricted build with GCC 11.4.0`** |
| **`z3`** | `/mnt/disks/shadow-data/bin/z3` & `/usr/bin/z3` | `Z3 version 4.11.2 - 64 bit` (+ vendored Z3 in `movy` und `belobog`) |
| **`sui-prover` & `boogie`** | `/mnt/disks/shadow-data/bin/sui-prover`, `/mnt/disks/shadow-data/bin/sui-prover-bin`, `/mnt/disks/shadow-data/bin/boogie`, `/usr/local/bin/sui-prover` | **`sui-prover 1.5.3`** + `.NET SDK 8.0.133` + `Boogie` |
| **`revela`** | `/mnt/disks/shadow-data/bin/revela` & `/usr/local/bin/revela` | Stackless Bytecode v6 Decompiler (Release-Build aus `sui-revela`) |
| **`move-analyzer`** | `/mnt/disks/shadow-data/bin/move-analyzer` | Move LSP & AST/Type-Analyzer |
| **`sui_rpc_shim.py`** | `/mnt/disks/shadow-data/bin/sui_rpc_shim.py` | Läuft auf `:9000` & `:9001` (GraphQL `https://graphql.mainnet.sui.io/graphql` + lokaler BCS-Cache) |

### 4.3 Status der 5 Datenbank-Schichten
1. **Neo4j Master-Graph (`L3`, Docker `shadow-neo4j`):** Läuft jetzt strikt auf `127.0.0.1:7474` / `127.0.0.1:7687` mit **`NEO4J_server_memory_heap_initial__size=12G`**, **`NEO4J_server_memory_heap_max__size=16G`**, **`NEO4J_server_memory_pagecache_size=16G`** und **`NEO4J_dbms_memory_transaction_total_max=8G`** (`2.470` Knoten, `1.405` Kanten, `542` `VerifiedFinding`-Knoten).
2. **Kùzu Embedded Graph (`L2`, `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db`):** `797 MB` (`485` `MultiDefectComboNode`, `180` `DualGraphNode`, `796` `TripletState`, `147` `MoveFunction` + `kuzu_cpg.db` `15 MB`).
3. **Sophia III Episodic Memory (`L9`, `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db`):** `1,1 MB` SQLite + `sophia_anti_loop.db` (`36 KB`) + `sync_delta_log.jsonl` (`28 MB`).
4. **Cloud Spanner (`shadow1 / shadow_unified_graph`):** `1.670` `GraphNodes`, `1.999` `GraphEdges`, `542` `VerifiedFindings`.
5. **BigQuery (`shadow_asi_arch`):** `373.740` Zeilen in `function_defect_eval_space`, `4.060` Zeilen in `combinatorics_4060_full_space`, `1.863` Zeilen in `verified_findings_v4_catalog`.

---

## 5. Technischer Vorbereitungsplan für die nächsten Custom-Builds (Wartet auf User-Freigabe!)

Bevor die nächsten Custom-Builds gebaut und ausgerollt werden, sind hier alle **6 identifizierten Baustellen und ihre exakte technische Lösung** dokumentiert:

### 5.1 Baustelle 1: Ersatz des Dummy-Workers `dual_solver_racing_worker.py` (`PID 205177`) durch echtes `cvc5 1.4.2` + `Z3` SMT-LIB2 Racing
- **Ist-Zustand:** `dual_solver_racing_worker.py` ruft in einer Endlosschleife (`sleep(0.5)`) immer dieselben 3 statischen 10-Zeilen-Funktionen (`solve_checked_shlw`, `solve_q64_64_rounding`, `solve_liquidation_dust`) über das Python-`z3`-Modul auf, nutzt **überhaupt nicht** das kompilierte Custom-Binary `/mnt/disks/shadow-data/bin/cvc5` (`v1.4.2 unrestricted build`) und verschwendet **92,3 % eines vCPU-Kerns**.
- **Vorbereitung für Custom-Build:**
  1. `PID 205177` beenden.
  2. Einen echten Dual-Solver-Consumer aufsetzen, der über `inotify` / Queue-Watcher neue Crash- und Queue-Seeds aus `/dev/shm/movy_belobog_bridge_seeds.json` und `belobog_runs/*/queue/` liest, daraus 256-Bit `QF_BV` SMT-LIB2-Constraints (`P1–P8`: `checked_shlw`, Q64.64 MulDiv-Asymmetrie, Share-Inflation, Liquidations-Dust) generiert und **parallel `/mnt/disks/shadow-data/bin/cvc5 --lang=smt2 --tlimit=5000` (`v1.4.2`) gegen `/mnt/disks/shadow-data/bin/z3 -smt2 -T:5`** ins Rennen schickt.

### 5.2 Baustelle 2: Vorbereitung der Custom-Harnesses für die 3 stagnierenden Movy-Läufe (`suilend`, `scallop_protocol`, `triplet2`)
- **Warum sie bei `executions: 5` stehen:**
  1. **`suilend_defensive_audit` (`suilend_isolated.move` & `multi_token_flash_swap.move`):**
     - `suilend_isolated.move` definiert `VulnerableReserveConfig`, `HardenedReserveConfig`, `Reserve<phantom T>` (`has key`) und `Obligation` (`has key, store`), besitzt aber **weder eine `fun init(ctx: &mut TxContext)` noch öffentliche Konstruktor-Funktionen**, die `transfer::share_object` aufrufen. Dadurch findet Movy beim `--only-init`-Lauf keine erzeugbaren `Reserve`- oder `Obligation`-Objekte im In-Memory-Ledger!
     - `multi_token_flash_swap.move` hat `public fun new_pool<X, Y>(ctx: &mut TxContext): TriPool<X, Y>`, benötigt aber konkrete Typ-Instanziierungen (`--test-ty`) und einen Wrapper, der `TriPool<X, Y>` als `SharedObject` teilt.
  2. **`scallop_protocol` (`0xefe8b36d...`) & `triplet2`:**
     - Wurden mit `--onchains 0xefe8b36d...` (ohne `-l`) gestartet. Da Movy `init()` nur für lokal per `-l` deployte Pakete ausführt und für `--onchains` die existierenden Mainnet-Shared-Objects (`Version`: `0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7`, `Market`: `0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9`, `CoinDecimalsRegistry`: `0x16ab2a62...`) im Cache/Object-Pool benötigt, konnte keine der 48 Scallop-Funktionen aufgerufen werden.
- **Vorbereitung für Custom-Build:**
  - In `suilend_isolated.move` und `multi_token_flash_swap.move` eine `fun init(ctx: &mut TxContext)` + öffentliche Initialisierungs-Entry-Funktionen (`init_shared_reserve_and_obligation<T>`, `init_shared_tripool<X, Y>`) und `movy_pre_*` / `movy_post_*` Orakel-Hooks einbauen.
  - Für `scallop_protocol` und `triplet2` die 3 Scallop-Mainnet-Shared-Objects (`Version`, `Market`, `CoinDecimalsRegistry`) per GraphQL in `sui_rpc_cache.json` injizieren **und** `-l /mnt/disks/shadow-data/movy_targets/scallop_protocol` + `--deploy-at 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf` nutzen.

### 5.3 Baustelle 3: Vorbereitung für Belobog `onchain_defi_ptb` (26,58 Mio. Seeds / 36,38 Mrd. Instruktionen) & `heavy_multitarget` (89.802 Queue-Seeds)
- **Ist-Zustand:** Der 44-Byte Base58-Digest-Bug (`"11111111111111111111111111111111111111111111"`) in den 6 Objekt-Einträgen von `sui_rpc_cache.json` ist bereits auf 32 Bytes (`32x '1'`) repariert (`task-84`).
- **Vorbereitung für Custom-Build:**
  - Beim nächsten Belobog-Rollout muss ein frisches LMDB-Cache-Verzeichnis (`/dev/shm/belobog_cache_onchain_v2`) übergeben werden, damit Belobog nicht einen alten fehlerhaften 44-Byte-Digest aus einer alten `data.mdb` liest.
  - Für `source_cetus_clmm` (`PID 1319506`, aktuell bei `seeds_counts: 9`) muss analog ein kleiner konkreter Entry-Wrapper (`cetus_fuzz_harness.move` mit konkreten Typen `<0x2::sui::SUI, 0x2::sui::SUI>`) im Target-Ordner ergänzt werden, da Belobogs Source-Mode generische `<CoinTypeA, CoinTypeB>`-Funktionen ohne Typ-Instanziierung überspringt.

### 5.4 Baustelle 4: Vorbereitung der weiteren Custom-Builds in `/mnt/disks/shadow-data/upstream_frameworks/`
Alle 9 Upstream-Repositories liegen vollständig geklont unter `/mnt/disks/shadow-data/upstream_frameworks/` bereit:
1. **`upstream_frameworks/belobog`:** Enthält sowohl unseren gepatchten Stand (`crates/`) als auch das saubere Original-Backup (`crates.bak_upstream/`). Für den nächsten Custom-Build sollte zusätzlich in `crates/fuzz/src/metrics.rs` sichergestellt werden, dass `eval.json` bei jedem Flush parallel zu `eval.jsonl` aktualisiert wird (damit Monitoring-Tools in beiden Dateien immer den aktuellen `cycle` und `instructions_sum` sehen).
2. **`upstream_frameworks/movy`:** Enthält `crates/movy-fuzz`, `crates/movy-sui`, `crates/movy-analysis`. Für den nächsten Custom-Build können unsere domänenspezifischen Sui-DeFi-Orakel (`LagWindowOracle`, `ShareInflationOracle`, `RoundingDrainOracle`, `VersionSkewOracle`) direkt neben `InfiniteLoopOracle` in `crates/movy-fuzz/src/oracles/` einkompiliert werden, sodass Movy nicht nur `InfiniteLoopOracle` (`pc: 5` / `pc: 36`), sondern alle 8 mathematischen Defektmodelle (`M1–M8` / `P1–P8`) nativ im Hot-Path meldet!
3. **`upstream_frameworks/move-fuzz` & `upstream_frameworks/ityfuzz`:** Liegen unter `/mnt/disks/shadow-data/upstream_frameworks/move-fuzz` (`custom_mutators/`, `dicts/`) und `/mnt/disks/shadow-data/upstream_frameworks/ityfuzz` bereit.
4. **`upstream_frameworks/sui-prover` (`v1.5.3`) & `upstream_frameworks/cvl-move-proto` (`cvlm`):** Liegen kompiliert in `/mnt/disks/shadow-data/bin/sui-prover` (`1.5.3`) + `/mnt/disks/shadow-data/bin/boogie` vor; müssen in der Pipeline immer mit `--path /mnt/disks/shadow-data/move_targets/<pkg>` aufgerufen werden.
5. **Netzwerk-Härtung (`sui_rpc_shim.py` & `sui-fork-real`):** Beim nächsten Custom-Build-Neustart `sui_rpc_shim.py` von `0.0.0.0:9000/9001` auf `127.0.0.1:9000/9001` binden (genau wie `shadow-neo4j` bereits auf `127.0.0.1:7474/7687` gehärtet wurde) und die redundante Test-Fork-Instanz auf `:9099` (`PID 2785546`) entfernen.

---

## 6. §6: Forensische Tiefenanalyse: Warum Belobog ursprünglich ein Container war, was bei der Host-/Docker-Anpassung mit `sui-fork` passierte und woher die >50 GB RAM-Nutzung stammten

### 6.1 Container-Ursprung von Belobog vs. Host-Extraktion
1. **Ursprünglicher Belobog-Container (`abortfuzz/belobog`):**
   - Belobog wurde ursprünglich als kompletter Container ausgeliefert, in dem `/usr/local/bin/belobog`, der gepatchte `sui-fork`-Server (`wtdcode/sui` `sota-fullspeed`), die `libmdbx`-Umgebung und die Bytecode-v6-Systempakete (`0x1`, `0x2`, `0x3`) in einer festen Verzeichnis- und Port-Struktur lagen.
2. **Hat die Kopie aus dem Container mit `sui-fork` geklappt?**
   - **JA, im Gold-Lauf (`archive_gold_20261103/onchain_defi_ptb_222438`) hat die Kopplung zwischen dem herauskopierten `belobog` und `sui-fork` mit gigantischem Durchsatz funktioniert:**
     - Dort hat `onchain_defi_ptb` über **`33.110` Zyklen** insgesamt **`26.575.451` (26,58 Millionen) PTBs** und **`36.377.493.655` (36,38 Milliarden!) MoveVM-Instruktionen** ausgeführt und einen **`6,76 MB` großen `meta.json` Typ-Graphen** sowie **`89.802` Queue-Seeds (`heavy_multitarget`)** aufgebaut!
     - **Genau in dieser Phase lag die echte RAM-Nutzung bei über 50 GB RAM und voller CPU-Last**, weil:
       1. der Concolic-Execution-Baum von Belobog + die 16 GB Z3-Arena (`solver.rs`) für 26,58 Mio. Seeds voll im Speicher lagen,
       2. `sui-fork-real` mit 16 GB RocksDB-Block-Cache lief,
       3. die `libmdbx`-Datenbanken (`--cache-db`, `--fork-db`) und die `89.802` Queue-Seeds im Kernel-Pagecache / `/dev/shm` gehalten wurden.
3. **Warum es danach bei einem späteren Neustart abbrach und auf ~2–6 GB RAM fiel:**
   - Als später ein Skript in `sui_rpc_cache.json` 6 Objekt-Einträge mit einem **44-stelligen statt 32-stelligen Base58-`previousTransaction`-Digest** (`"11111111111111111111111111111111111111111111"`) einfügte, brach der große `onchain_defi_ptb`-Prozess beim Laden des Caches sofort mit `Invalid array length, expecting 32` ab!
   - Gleichzeitig liefen nur noch die 3 kleineren lokalen `source_*`-Prozesse, und `shadow-neo4j` war im Docker-Container ohne explizite 32-GB-RAM-Flags gestartet worden (`864 MB` RSS).
   - **Beides ist jetzt behoben:** Die 6 Base58-Digests in `sui_rpc_cache.json` sind auf exakt 32 Bytes repariert, und `shadow-neo4j` läuft mit 32 GB RAM-Zuweisung (`12G/16G` Heap + `16G` Pagecache) auf `127.0.0.1:7687`.

---

## 7. §7: Forensische Aufklärung zu `eval.json` vs. `eval.jsonl` und warum der Graph-/Queue-Speicher in Belobog überschrieben wurde

1. **Warum `eval.json` überschrieben wurde und nur kurz (`cycle: 0`) war:**
   - In `upstream_frameworks/belobog/crates/belobog/src/fuzz.rs` (Zeilen 726–755) und `metrics.rs` wurde beim Einbau der JSON-Lines-Telemetrie (`--debug-eval-metrics --debug-eval-metrics-cycles 10`) festgelegt, dass alle laufenden Metriken alle 10 Zyklen in **`eval.jsonl`** angehängt werden (`33.111` Zeilen im Gold-Lauf, `18.470` Zeilen in `source_suilend`, `11.618` Zeilen in `source_navi`).
   - Die Datei **`eval.json`** wurde dagegen nur einmalig beim Prozessstart mit `"cycle": 0` initialisiert und erst nach Ablauf von `--time-limit` überschrieben. Jeder vorzeitige Neustart überschrieb `eval.json` wieder mit einer kurzen Initial-Datei!
2. **Warum Queue und Graph (`meta.json`) bei früheren Starts gelöscht wurden:**
   - In `fuzz.rs` (Zeilen 508–529) löschte Belobog automatisch `queue/` und `crashes/` (`std::fs::remove_dir_all`), sobald `config.json` jünger als 20 Minuten war (was durch `touch config.json` in alten Startskripten ausgelöst wurde), und überschrieb dabei auch `meta.json` (den serialisierten `MoveTypeGraph`).
3. **Dauerhafte Behebung im Custom-Build (§21 in `docs/67`):**
   - In `metrics.rs` wird bei jedem 10-Zyklen-Flush neben `eval.jsonl` auch `eval.json` atomar aktualisiert.
   - In `fuzz.rs` wird das Löschen von `queue/`, `crashes/` und `meta.json` beim Start hart deaktiviert.

---

## 8. §8: Movys integrierte Graph-Architektur (`movy-analysis`, `movy-fuzz`, `TreeTracer`) vs. bloße `eval`-Logs

Movy v0.0.4 (`BitsLabSec/movy`) hat **Graphen nativ im Kern integriert** und speichert weit mehr als nur eine Text-Evaluation:
1. **Statischer Call- & Type-Graph (`movy analysis export-repo-info / export-call-graph / export-type-graph`):**
   - Erzeugt die SQLite-Graphdatenbank `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` mit **173 Modulen, 1.801 Funktionen, 3.204 Call-Edges, 301 Structs und 1.571 Function-Metadata-Rows**.
2. **Interner PTB-Typ- & Objekt-Abhängigkeitsgraph (`movy-fuzz`):**
   - Konstruiert im Speicher den Producer-Consumer-Graphen über alle `SharedObjects`, `Capabilities`, `Receipts` (Hot Potatoes) und generischen `<T>`-Typen der geladenen Pakete.
3. **Dynamischer Ausführungsbaum (`TreeTracer` in `movy-sui`) & 64-KiB LCOV Bitmap (`TraceMap<HitCount>`):**
   - Speichert für jeden interessanten Pfad und jeden der **38 Crashes** (`crashes/*.json`) den kompletten PTB-Sequenzgraphen inkl. Funktionsaufrufen, Argument-Verkettungen (`Result(0) -> Argument(1)`) und Bytecode-Offsets (`pc`).
4. **Direkte Kopplung im Custom-Build (§20 & §22 in `docs/67`):**
   - Jede Movy-Instanz exportiert ihren internen Call-/Type-Graphen direkt nach `/mnt/disks/shadow-data/movy_runs/<target>/movy_internal_graph.json` und synchronisiert ihn in **Kùzu (`data/memory/kuzu_db`)** und **Neo4j (`127.0.0.1:7687`)**.

---

## 9. §9: Verbindliche Ausführungs-Matrix für den Lead Architect (Prüfer) & die Subagenten (Umsetzung von `docs/67` §17–§23)

| Paragraph in `docs/67` | Technische Aufgabe für die Subagenten | Pflicht-Verifikation durch den Lead Architect („Prüfung mit Zweifel“) |
| :--- | :--- | :--- |
| **§17 (Hierarchie)** | Master Coordinator steuert Worker-Subagenten; kein Schritt ohne Rückmeldung an den Lead Architect. | Prüfung jedes Zwischenberichts vor Freigabe des nächsten Schritts. |
| **§18 & §19 (Belobog Custom-Build & `eval.json` / Graph-Fix)** | Patch von `metrics.rs` (atomarer Dual-Flush `eval.json` + `eval.jsonl`) und `fuzz.rs` (Kein `remove_dir_all` auf `queue/`, `crashes/`, `meta.json`); `cargo build --release` in `/mnt/disks/shadow-data/upstream_frameworks/belobog`. | Prüfe `git diff`, `sha256sum /usr/local/bin/belobog` und verifiziere, dass `eval.json` und `eval.jsonl` synchron alle 10 Zyklen wachsen. |
| **§20 & §22 (Movy v0.0.4 Custom-Build, Integrierte Graphen & Harnesses)** | 1. Export der integrierten Movy-Graphen (`export-call-graph`, `export-type-graph`, `shadow_unified_graph.sqlite3` $\to$ Kùzu/Neo4j).<br>2. Einbau der `fun init(ctx)` & Shared-Object-Harnesses für `suilend_defensive_audit`, `scallop_protocol` (inkl. `Version` + `Market` Shared Objects) und `cetus_fuzz_harness.move`.<br>3. Custom-Build von `upstream_frameworks/movy` inkl. erweiterter DeFi-Orakel. | Prüfe, dass die 3 zuvor bei `executions: 5` wartenden Movy-Instanzen (`suilend`, `scallop_protocol`, `triplet2`) sowie `source_cetus_clmm` in Belobog auf `>1.000+` Executions durchstarten und die Movy-Graphen in Kùzu/Neo4j sichtbar sind. |
| **§21 (Belobog + `sui-fork-real` Hochkapazitäts-Kopplung)** | Start von `onchain_defi_ptb` (mit repariertem 32-Byte-Digest-Cache & frischem `/dev/shm/belobog_cache_onchain_v2`) + `heavy_multitarget` (`89.802` Queue-Seeds) gegen `sui-fork-real :9002`. | Prüfe `ps aux --sort=-%cpu`, `free -h` (echter RAM-Anstieg durch große Queue & Fork-Cache) und `invalid_seeds: 0`. |
| **§22.2 (Echter `cvc5 1.4.2` + `Z3 4.11.2` Dual-Solver-Racer)** | Stopp des Toy-Skripts `dual_solver_racing_worker.py` (`PID 205177`); Start des echten SMT-LIB2-Racers mit `/mnt/disks/shadow-data/bin/cvc5` (`1.4.2`) und `/mnt/disks/shadow-data/bin/z3` (`4.11.2`) auf realen 256-Bit `QF_BV` Fuzzer-Constraints. | Prüfe, dass `PID 205177` beendet ist und echte `.smt2`-Beweise aus der Queue mit `cvc5 1.4.2` und `z3 4.11.2` gelöst und als Seeds rückinjiziert werden. |
| **§24 & §25 (Dynamische Checkpoints für Belobog/`sui-fork` + Movy Direkt-GraphQL & Aufgabenteilung)** | 1. **Kein hartcodierter Checkpoint in Belobog:** `executor.rs` unterstützt dynamische Checkpoints (`339738000`, `341905794` und jeden neuen Mainnet-Checkpoint) über `latest_protocol_config()` und dynamische `--checkpoint`-Übergabe.<br>2. **Movy Direkt-GraphQL (`-g`) & Multi-Stage (`M-1..M-7`):** Movy zieht über GraphQL selbständig neue Objekte/Typen und teilt sich die Arbeit mit Belobog (Movy = GraphQL + Kartesischer Graph-/Z3-/TreeTracer-Motor; Belobog = `--flash` + `meta.json` TypeGraph + `115.502` Queue-Seeds).<br>3. **Alle 10 Frameworks aktiv & verbunden:** `sui-prover 1.5.3` (`Boogie`), `Certora CVLM`, `Revela`, `Skry`, `Knowdit`, `PARALLAX / sui-fork-real (:9002 & :9005)`, `shadow-rust-controller` und alle 5 Datenbanken (`BigQuery`, `Spanner`, `Neo4j`, `Kùzu`, `Sophia III`). | Prüfe live, dass sowohl Checkpoint `339738000` (`:9002`) als auch dynamische neuere Checkpoints (`341905794+` auf `:9005` / GraphQL) fehlerfrei geladen sind, alle Crashes/Funde und Graphen in Echtzeit sichtbar sind und alle 10 Frameworks reale Ergebnisse liefern. |
| **§26 (Erhalt aller Tausenden Funde, direkt ablesbare PoCs, Prover-Synergie & Spanner/BigQuery-Pipeline)** | 1. **Kein Überschreiben von Funden/Graphen:** Alle historischen & neuen Funde (`405.312` BigQuery-Einträge, `542` Spanner-Findings, `925+` Movy-Objectives, Belobog-Crashes) bleiben `append-only` erhalten.<br>2. **Direkt lesbares PoC-Schema + Live-PTB-Replay auf `sui-fork-real` (`:9002` & `:9005`):** Jeder Fund enthält die exakte PTB-Befehlssequenz, Argumente, das `cvc5 1.4.2`/`Z3 4.11.2`/`Boogie` Gegenbeispiel und das `sui-fork-real` Replay-Ergebnis ($E_{\text{anom}}$).<br>3. **Spanner & BigQuery als aktive Daten-Pipeline:** Prüfung und Behebung versteckter Pipeline-Brüche zwischen BigQuery (`4.096 -> 373.740 -> 796`), Cloud Spanner (`ShadowUnifiedGraph` Seeds & Edges), Kùzu (`L2`), Neo4j (`:7687`) und `/dev/shm`. | Prüfe, dass Spanner (`shadow1.shadow_unified_graph`) und BigQuery aktiv mit den laufenden Engines gekoppelt sind und ein direkt lesbarer, vollständiger PoC-Katalog (`/mnt/disks/shadow-data/Shadow1/data/all_preserved_pocs_and_validated_findings.json`) aller aktuellen Crashes/Objectives inkl. `sui-fork-real` Validierung vorliegt. |



