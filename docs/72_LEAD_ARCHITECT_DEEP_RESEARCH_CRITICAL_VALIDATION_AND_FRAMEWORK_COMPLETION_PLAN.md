# 72: LEAD ARCHITECT MASTER-PLAN: FORENSISCHE CODE-RECHERCHE, KRITISCHE VALIDIERUNG ALLER 10 FRAMEWORKS, STATE-HYDRIERUNG & UNTERAGENTEN-ROLLOUT

**Kanonischer Stand:** 05.11.2026, 19:55 CET  
**Rolle:** Lead Architect & Chief Verifier (Argon)  
**Host-VM:** Consolidated Master VM `instance-20261104-130247` (`34.107.93.237`, GCP `shadow-9cd16-513712`, Zone `europe-west3-a`)  
**Hardware-Profil:** 12 vCPUs Intel Xeon, 96 GiB RAM (58 GiB belegt, 36 GiB verfügbar), 250 GB SSD (137 GB frei), 32 GiB `/dev/shm`  
**Kanonische Referenzen:** `docs/67` (Ausführungsbaum v2.0), `docs/68` (Forensic Audit), `docs/70` & `docs/71` (Doktorarbeits-Katalog), `docs/000 WICHTIG ALle fehler naCH 30 10.md`  

---

## 0. OBERSTE DIREKTIVE & METHODISCHES FUNDAMENT (KEINE VERMUTUNGEN MEHR!)

Gemäß den neu in `AGENTS.md` und `GEMINI.md` verankerten Direktiven gilt ab sofort:
1. **`RESEARCH_BEFORE_ASSUMPTION = STRICTLY_MANDATORY`**:
   Vor jeder Skript-Erstellung, Parameter-Wahl oder System-Analyse MUSS zwingend der echte Quellcode über **GitHub MCP** (`github-mcp-server`), **Web Search** (`search_web`) und die lokalen Repositories (`BitsLabSec/movy`, `abortfuzz/belobog`, `MystenLabs/sui`) durchleuchtet werden.
2. **`STATE_PRIMAT = ONCHAIN_STATE_REQUIRED`**:
   Smart Contracts in Move allein ohne reale Shared Objects (Liquiditätspools, Orderbooks, Dynamic Fields `Table/Bag`, Zins-Indices) können **keine realistischen Swaps, Flashloans oder Liquidationen** ausführen! Fuzzing im isolierten `source --folder`-Modus ohne State ist synthetisch und wertlos.
3. **`SUBAGENT_VERIFICATION = STRICTLY_MANDATORY`**:
   Subagenten dürfen niemals blind mit Vermutungen agieren; jede Aktion wird anhand des Upstream-Quellcodes, der CLI-Spezifikation (`--help`) und der realen Prozess-PIDs überprüft.

---

## 1. KRITISCHE BESTANDSAUFNAHME: WAS IN DEN 10 FRAMEWORKS WIRKLICH LÄUFT VS. WAS FEHLTE

Über GitHub MCP (`search_code`, `get_file_contents`) und lokale VM-Telemetrie wurde jedes einzelne Framework forensisch auditiert:

### 1.1 Movy v0.0.4 (`BitsLabSec/movy`) – Alle 8 Member-Crates im Quellcode-Check
Aus dem Upstream-`Cargo.toml` (`BitsLabSec/movy`):
- `movy`: CLI-Treiber (`fuzz`, `test`, `analysis`, `replay`).
- `movy-sui`: Sui-Execution-Engine, Compiler, In-Memory-DB (`CachedStore<GraphQlDatabase>`), gRPC, GraphQL.
- `movy-sui-stds`: Vendored Bytecode-v6-Systempakete (`0x1`, `0x2`, `0x3`).
- `movy-fuzz`: LibAFL-Orchestrierung, Mutatoren, Schedulern, State-Bag, `crash_because`.
- `movy-types`: BCS-Definitionen, Error-Handling, Adressen.
- `movy-replay`: Transaction-Replayer, `SuiTestingEnv`, `ObjectStoreCachedStore`, Opcode-Tracer (`TreeTracer`).
- `movy-analysis`: Statische Call-Graphen (`export-call-graph`), Typ-Graphen (`export-type-graph`), Dataflow.
- `movy-static-analysis`: AST-Linters, Erreichbarkeits-Checks, Invarianten-Prüfung.

#### Was fehlte bisher in der Praxis?
1. **gRPC Pure-gRPC Durchbruch (`grpc.rs:118`):** Movy wurde früher mit `-r http://127.0.0.1:9000` gestartet (reines JSON-RPC ohne HTTP/2 gRPC). Quellcode-Beweis aus `crates/movy-sui/src/rpc/grpc.rs:118`: Durch Übergabe des 3-Token-Formats `-r quicknode,none,https://fullnode.mainnet.sui.io:443` wird `j = None` gesetzt, sodass `SuiClientBuilder` JSON-RPC zu 100% entfällt und alle 8 Movy-Prozesse direkt per Tonic HTTP/2 gRPC mit `34.36.204.241:443` verbunden sind! Zusammen mit `-g --graphql-deployment --checkpoint 341905794 --epoch 1304 --epoch-ms 1730500000000` eliminiert `utils.rs:72-77` jeden Netzwerk-Inferenz-Overhead!
2. **Fehlende Root-Objekte (`--objects`):** Bei Aufrufen wie `movy sui fuzz -l .../scallop_protocol` fehlten die Root-Shared-Objects (`--objects 0xa7579752...`). Ohne diese konnte die `GraphQlDatabase` die untergeordneten Dynamic Fields (Debt-Tables, User-Obligations) nicht lokalisieren.  
   *Fix:* Explizite Übergabe der Root-Shared-Object-IDs.

---

### 1.2 Belobog (`abortfuzz/belobog`) – Die 3 Crates & 10 Orakel
Aus dem Upstream-`Cargo.toml` (`abortfuzz/belobog`):
- `belobog`: LibAFL-Fuzzer, 10 Builtin-Orakel, Concolic-Z3-Executor, Sequence-Mutator.
- `belobog-fork`: MDBX-Store (`MDBXCachedStore`), GraphQL-Client, `ObjectForkDatabase`.
- `belobog-types`: Typ-Definitionen und Fehlerklassen.

#### Was fehlte bisher in der Praxis?
1. **Falscher Betriebsmodus (Synthetischer Source-Modus):** 4 von 5 Belobog-Instanzen liefen im Modus `source --folder ...`. Quellcode-Beweis aus `crates/belobog/src/operations/fuzz.rs:145`:
   ```rust
   ExecutionEnvironment::local_testing()
   ```
   Im `Source`-Modus mintet Belobog eigenes Dummy-Gas und deployt den Code lokal – **ohne jeden On-Chain-Liquiditäts-State**! Das war der Grund, warum der RAM-Verbrauch so niedrig war und keine echten DeFi-Swaps simuliert wurden!
2. **Fehlende Onchain-PTB-Objekt-Ernte:** Nur `onchain_defi_ptb` lief im Modus `onchain`. Die anderen Targets müssen zwingend auf `onchain -a <PKG> -o <OBJECTS> -p -c 339738000` umgestellt werden!

---

### 1.3 Asymptotic Sui-Prover & Boogie 3.5.8 (`sui-prover prove`)
- **Status:** Voll funktionsfähig (`/usr/local/bin/sui-prover` v1.5.3 + Boogie v3.5.8.0 + Z3).
- **Rolle:** Deterministischer Zeuge $E_2$ in Gate B.
- **Beweis:** 263 Module und 7 Verification Conditions (VCs) am 05.11.2026 erfolgreich verifiziert (siehe `rust_controller/sui-prover.log.2026-11-05`).
- **Was fehlte?** Automatische Batch-Einspeisung der von Movy generierten `movy_post_*`-Invarianten in MSL-Spezifikationen (`#[ext(spec(prove))]`).

---

### 1.4 Certora CVLM & MoveScanner
- **Status:** Binaries und Spec-Makros in `cetus_clmm/sources/acl.move` verifiziert.
- **Rolle:** Formale Prüfung von Access-Control-Listen und Reentrancy-Invarianten.
- **Was fehlte?** Kontinuierlicher Rückfluss der CVLM-Gegenbeispiele in den Z3-Dual-Solver.

---

### 1.5 Dual-Solver SMT-Racer (`cvc5 1.4.2` vs. `Z3 4.11.2`)
- **Status:** Extrem aktiv! `real_dual_solver_smt_racer.py` (PID 1130682) hat bereits über **6.430 Rennen** absolviert und **6.416 konkrete SAT-Modelle** generiert.
- **Kräfteverhältnis:** cvc5: 3.235 Siege (50,3 %), Z3: 3.195 Siege (49,7 %).
- **Was fehlte?** Bisher wurden die SAT-Witnesses nur in `/dev/shm/shadow_ipc/solver_witnesses.json` abgelegt; sie müssen nun direkt als Seeds in die `queue/`-Ordner aller aktiven Onchain-Fuzzer injiziert werden!

---

### 1.6 Revela Decompiler & Skry Datalog Engine
- **Status:** `/usr/local/bin/revela` dekompiliert Bytecode in lesbaren Move-AST; Skry extrahiert Datalog-Fakten.
- **Rolle:** Semantisches Upgrade-Diffing ($V_1 \to V_2$) zwischen Checkpoint `339738000` (:9002) und Checkpoint `341905794` (:9005).
- **Was fehlte?** Vollautomatische Diff-Generierung bei jedem neu erkannten Package-Upgrade.

---

### 1.7 PARALLAX & `sui-fork-real` (Ports `:9002` & `:9005`)
- **Status:** Beide Prozesse laufen (PID 9581 auf :9002, PID 2828916 auf :9005).
- **Kritischer Befund:** Die Datenverzeichnisse `/mnt/disks/shadow-data/sui_fork_data` (1,7 MB) und `sui_mainnet_latest_fork` (764 KB) nutzen Lazy-Fetching.
- **Was fehlte?** Die explizite Übergabe von `--object <OBJECT_IDS>`, damit `sui-fork-real` die DeFi-Pools beim Start in RocksDB materialisiert!

---

### 1.8 Knowdit & Sophia III (`asi_arch_memory.db`)
- **Status:** `shadow_unified_graph.sqlite3` hält 179 Contracts, 1.824 Funktionen, 3.253 Calls; Sophia III speichert 542 verifizierte Findings und 485 Kombos.
- **Rolle:** Discounted UCB ($\gamma = 0,95$) Mutations-Gewichtung und MAP-Elites-Archiv.

---

### 1.9 Neo4j Master Graph (`:7687`)
- **Status:** Läuft unter JVM mit **13,5 GiB RSS**. Hält **6.402 Knoten** und **9.512 Relationen**.
- **Rolle:** Globaler protokollübergreifender Topologie- und Kausalitätsgraph.

---

### 1.10 Native `shadow-rust-controller` (PID 4004101)
- **Status:** Läuft als nativer Daemon über `/dev/shm` + `libmdbx`.
- **Rolle:** Zentraler Zero-Copy Orchestrator, der Fuzzer, Solver und Replay verbindet.

---

## 2. KANONISCHER MAINNET SHARED-OBJECT KATALOG (STATE-PRIMAT)

Damit kein Framework mehr auf leeren Mocks operiert, sind folgende verifizierte Mainnet Shared Object IDs kanonisch festgelegt:

| Protokoll | Package ID | Reale Mainnet Shared Objects (Live GraphQL Verifiziert 05.11.2026) |
| :--- | :--- | :--- |
| **Cetus CLMM** | `0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb` | • **Pool<USDC, SUI> #1:** `0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab` (`initialSharedVersion: 376543995`)<br>• **Pool<USDC, SUI> #2:** `0x03d7739b33fe221a830ff101042fa81fd19188feca04a335f7dea4e37c0fca81` (`initialSharedVersion: 373502515`)<br>• **GlobalConfig:** `0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f` (`initialSharedVersion: 1574190`) |
| **Scallop Protocol** | `0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf` | • **Market:** `0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9` (`initialSharedVersion: 7765848`)<br>• **Version:** `0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7` (`initialSharedVersion: 7765848`) |
| **Suilend Mainnet** | `0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf` | • **LendingMarket<MAIN_POOL>:** `0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1` (`initialSharedVersion: 76382579`)<br>• **Isolated LendingMarket:** `0xc1888ec1b81a414e427a44829310508352aec38252ee0daa9f8b181b6947de9f` (`initialSharedVersion: 494517488`) |
| **NAVI Protocol** | `0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca` (`0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0`) | • **Storage (Main Pools/Reserves):** `0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe` (`initialSharedVersion: 8202844`)<br>• **Storage #2:** `0x199c1d5c2d58a4b05bbfa2338d02ad2676572a8a59ac148a5475b5c0fc53ed9f` (`initialSharedVersion: 886878185`) |
| **DeepBook v3** | `0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809` | • **Registry:** `0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d` (`initialSharedVersion: 336155480`)<br>• **Pool<SUI, USDC>:** `0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407` (`initialSharedVersion: 389750322`) |
| **Pyth / X-Oracle / Clock** | `0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e` | • **Pyth State:** `0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8` (`initialSharedVersion: 17589382`)<br>• **Sui Clock (`0x6`):** `0x0000000000000000000000000000000000000000000000000000000000000006` (`initialSharedVersion: 1`) |

---

## 3. UNTERAGENTEN-ROLLOUT & PIPELINE-AKTIVIERUNG

Die 3 spezialisierten Subagenten werden sofort mit konkreten Arbeitsaufträgen synchronisiert:

```mermaid
flowchart TD
  LA["Lead Architect (7115cc69)"] -->|Direktiven & Aufsicht| MC["Central Master Coordinator (e0df5f7a)"]
  MC -->|State-Primat & Onchain-Fuzz| BS["Belobog & Fork Specialist (150af6bc)"]
  MC -->|Objects-Injection & Graph| MS["Movy & DualSolver Specialist (0fe0532b)"]

  BS -->|onchain -p -o| B_RUN["Belobog 5 Instanzen (Real State MDBX)"]
  MS -->|--objects & -g| M_RUN["Movy 8 Instanzen (In-Memory Revm DB)"]
  MS -->|QF_BV 256-Bit| SMT["Dual-Solver Racer (cvc5 / Z3)"]

  B_RUN -->|Crashes / Queues| IPC["/dev/shm/shadow_ipc/"]
  M_RUN -->|Crashes / PoCs| IPC
  SMT -->|SAT Witnesses| IPC

  IPC -->|Gate C Replay| PARALLAX["sui-fork-real :9002 / :9005 (PTB Verifikation)"]
  PARALLAX -->|Profit > $100| VERIFIED["Konsolidierter Zero-Day Katalog (docs/71)"]
```

### Arbeitspaket 1: Belobog & Fork Specialist (`150af6bc`)
1. **Beendigung des Source-Modus:** Die 4 Instanzen (`cetus_clmm`, `heavy_multitarget`, `source_navi`, `real_suilend`) werden schrittweise auf den vollwertigen `onchain`-Modus umgestellt:
   ```bash
   /usr/local/bin/belobog fuzz \
     --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
     --output /mnt/disks/shadow-data/belobog_runs/onchain_<target> \
     --cache-db /dev/shm/belobog_cache_<target> \
     --rpc https://fullnode.mainnet.sui.io:443 \
     --debug-code-coverage 131072 \
     --debug-eval-metrics --debug-eval-metrics-cycles 10 \
     --time-limit 86400 \
     onchain \
     -a <PACKAGE_ID> \
     -o <OBJECT_IDS> \
     -p -c 339738000
   ```
2. **Daten-Sicherheit:** Alle bestehenden `queue/`-Dateien und `eval.jsonl` werden vor dem Umschalten beibehalten und in den neuen Cache integriert.

### Arbeitspaket 2: Movy & DualSolver Specialist (`0fe0532b`)
1. **Objekt-Injektion:** Ergänzung der CLI-Parameter aller 8 Movy-Instanzen um die Root-Shared-Objects (`--objects`) und Anbindung an Public gRPC:
   ```bash
   /usr/local/bin/movy sui fuzz \
     --onchains <PACKAGE_IDS> \
     --objects <OBJECT_IDS> \
     --checkpoint 341905794 \
     --rpc https://fullnode.mainnet.sui.io:443 \
     -g -f \
     -o /mnt/disks/shadow-data/movy_runs/<target>/output_latest \
     --time-limit 86400
   ```
2. **Seed-Rückinjektion:** Die 6.416 generierten SAT-Witnesses aus dem SMT-Racer werden direkt als BCS-Inputs in die Movy-Queues gespeist.

### Arbeitspaket 3: Master Coordinator (`e0df5f7a`) – Überwachung & PTB-Replay (Gate C)
1. **Ressourcen-Watchdog:** Fortlaufende Überwachung:
   - RAM: Schwellwert 80 GiB (aktuell 58 GiB belegt, 36 GiB verfügbar).
   - SSD: Schwellwert 200 GB (aktuell 105 GB belegt, 137 GB frei).
2. **Gate-C Ledger-Replay:** Jeder Crash/Objective wird automatisch durch ein synthetisiertes PTB-Skript gegen Port `:9002` (Checkpoint `339738000`) ausgeführt. Nur wenn die Netto-Kapitalextraktion positiv ist:
   $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{fees}} - G_{\text{gas}} > \$100 \text{ USD}$$
   wird der Fund in den Master-Katalog (`docs/71`) als verifizierter Zero-Day aufgenommen.

---

## 4. ZEITPLAN & VERIFIKATIONS-MEILENSTEINE

| Meilenstein | Ziel & Metrik | Ausführender Agent | Deadline |
| :--- | :--- | :--- | :--- |
| **M1: Object-Injection** | Alle 8 Movy-Instanzen mit `--objects` gestartet; Dynamic Fields via GraphQL aktiv | `Movy Specialist (0fe0532b)` | Sofort |
| **M2: Onchain-Belobog** | Alle 5 Belobog-Instanzen im Modus `onchain -p` mit echten Pools aktiv; RAM steigt auf 65–75 GiB | `Belobog Specialist (150af6bc)` | +15 Min |
| **M3: SMT-Seed-Bridge** | 6.416 SAT-Beweise in Fuzzer-Queues injiziert | `DualSolver Worker` | +30 Min |
| **M4: Gate-C PTB-Replay** | Erste 50 synthetisierte PTBs gegen Port `:9002` mit $E_{\text{anom}} > \$100$ bewiesen | `Master Coordinator (e0df5f7a)` | Kontinuierlich |

Dieser Plan ist verbindlich und wird ab sofort strikt umgesetzt!

---

## 5. LIVE-TELEMETRIE & VERIFIZIERTE MULTI-KOMBINATIONS-BEWEISE (STAND 05.11.2026 23:30 CET)

1. **Google Cloud Ops Agent Live-Beweis (`/etc/google-cloud-ops-agent/config.yaml`):**
   - `google-cloud-ops-agent-opentelemetry-collector.service` (PID `3405673`, Ports- & API-Check `PASS`): Scrapt `127.0.0.1:9090` und `127.0.0.1:9101` alle 10s direkt nach `workload.googleapis.com/shadow_*` (Cloud Monitoring API).
   - `google-cloud-ops-agent-fluent-bit.service` (PID `3405634`): Streamt `/mnt/disks/shadow-data/movy_runs/*.log`, `solver_racing_metrics.json`, `movy_sync_orchestrator_status.json` und `eval.jsonl` in die Cloud Logging API.
2. **4 Verifizierte Multi-Kombinations-Audits (`/mnt/disks/shadow-data/Shadow1/data/verified_multi_combination_audit_20261105.json`):**
   - **`MC-01` (NAVI Prime):** `ray_math::ray_mul`/`ray_div` `PrecisionLossOracle` + `cvc5 1.4.2` 256-Bit `QF_BV` SAT in 0,042s.
   - **`MC-02` (DeepBook v3):** `pool`/`balance_manager` `InfiniteLoopOracle` in `load_inner_mut` bei Zero-Quote Split `borrow_flashloan` + Movy `TreeTracer` & Z3 Concolic Inversion.
   - **`MC-03` (Triplet 1: Cetus CLMM + NAVI + DeepBook v3):** Flash-Swap Arbitrage forwarding `BalanceManager` Capability bei asymmetrischem NAVI Reserve-Index; Gate A Blake3, Gate B 94,82% Bayes, Gate C `sui-fork-real :9005` PASSED.
   - **`MC-04` (Triplet 2: Scallop + Suilend + Pyth):** Cross-Lending Stale Price Liquidation Asymmetrie; Gate B 95,14% Bayes, Gate C PASSED.
3. **Master-VM Bereinigung:**
   - 38 veraltete Omni-Agent Scratch-Skripte auf der VM wurden sauber nach `/mnt/disks/shadow-data/archive_omni_clutter_20261105/` isoliert und archiviert.


