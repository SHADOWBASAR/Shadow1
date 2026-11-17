# 62. MASTER BLUEPRINT: 96/128 GB SINGLE-VM ARCHITEKTUR (`instance-20261104-130247` IN `shadow-9cd16-513712`), 7+ FRAMEWORKS, DATENBANKEN & MATHEMATISCHE MODELLE

**Status:** Kanonisches Single-Source-of-Truth Architektur- und Migrationsdokument (Stand: `2026-11-04`)  
**Zweck:** Vollständige Hardware-, OS-Image-, Framework-, GraphQL/MDBX-, Datenbank- und Mathematik-Spezifikation für den sauberen, stufenweisen Aufbau unserer neuen **96 GB RAM / 12 vCPU Intel Xeon Master-VM (`instance-20261104-130247`)** im neuen Projekt **`shadow-9cd16-513712`** (Konto `fatmabasar001@gmail.com`), sodass kein erneutes Scannen des Repositories nötig ist und alle Speicher (`BigQuery 373.740`, `796 Triplets`, `Graphnosis`, `Neo4j`, `Kùzu`, `Sophia III`) verlustfrei im neuen Projekt laufen.

> [!IMPORTANT]
> **STRIKTE PROJEKT-ID-TRENNUNG (NIEMALS VERWECHSELN!):**
> Da beide Projekte den Anzeigenamen `shadow-9cd16` tragen, gilt für alle `gcloud`-, `bq`- und Python/Rust-Befehle zwingend die eindeutige **Project ID**:
> | Rolle | Google-Konto | Anzeigename | **Exakte GCP Project ID** | Aktive Ressourcen |
> | :--- | :--- | :--- | :--- | :--- |
> | **NEUES PRIMÄR-PROJEKT (Aktiv)** | `fatmabasar001@gmail.com`<br>(+ IAM `Ersin-basar@gmx.de`) | `shadow-9cd16` | **`shadow-9cd16-513712`** | **Neue Master-VM:** `instance-20261104-130247` (`34.107.93.237`, `europe-west3-a`, 12 vCPUs, 94 GiB / 96 GB RAM, 250 GB SSD, 32 GB `/dev/shm`, Ubuntu 24.04.5 LTS Pro)<br>**BigQuery:** `shadow-9cd16-513712:shadow_asi_arch`<br>**GCS Data Lake:** `gs://shadow-knowledge-base-513712`, `gs://shadow-513712-asi-knowledge` |
> | **ALTES QUELL-PROJEKT (Nur Lesen/Quelle)** | `Ersin-basar@gmx.de` | `Shadow` | **`shadow-9cd16`** (`624385004845`) | Quelle für BigQuery (`shadow-9cd16:shadow_asi_arch`), GCS Buckets & Disk-Snapshots vom 03.11.2026 |
> | **ALTER WORKER 1 (Nur Seed-Quelle)** | `Ersin-basar@gmx.de` | `My First Project` | **`project-c3b3d2b0-8271-4b4d-839`** | `instance-20261031-113732` (`34.72.77.248`, `us-central1-c`) — Quelle der 49.403 Gold-Seeds & MDBX-Caches |

---

## 1. VM-Hardware-Anforderungen & Optimales Linux/Ubuntu-Image

### 1.1 Reicht eine 8 vCPU Emerald Rapids VM mit 128 GB RAM?
**Antwort: 128 GB RAM ist die exakt richtige Speichergröße (kein OOM mehr möglich!). Bei den CPUs gibt es einen wichtigen GCP-Architekturpunkt zwischen 8 vCPUs und 16 vCPUs:**

1. **Warum 128 GB RAM zwingend und optimal sind (Exaktes RAM-Budget aller Frameworks):**
   | Komponente / Framework | Reale RAM-Allokation (Peak) | Technische Begründung |
   | :--- | :--- | :--- |
   | **1. Belobog (4 parallele Instanzen)** | **36 – 48 GB RAM** | 1x On-Chain PTB Superposition + 3x Source Invariant Fuzzer (`6–8 GB` Concolic-State-Heap pro Instanz) + **16 GB Z3 Solver Arena** (`memory_max_size = 16384` in `solver.rs`). |
   | **2. Belobog MDBX (`--fork-db` & `--cache-db`) + `/dev/shm`** | **20 – 24 GB RAM** | Zero-Copy Memory-Mapped MDBX (`ObjectForkDatabase` + `ObjectCacheDatabase` in `belobog-fork/src/db.rs` & `file.rs`) + In-Memory RPC/GraphQL-Cache auf `/dev/shm`. |
   | **3. PARALLAX & `sui-fork-real`** | **16 GB RAM** | RocksDB Mainnet State-Fork (Checkpoint `339738000`) mit `ROCKSDB_BLOCK_CACHE_SIZE_MB=16384` für 5.000 Dry-Runs/s. |
   | **4. Asymptotic Sui Move Prover + Z3 / cvc5 Racing** | **12 – 16 GB RAM** | Parallele Boogie-Verifikation (`#[ext(spec(prove))]`) + natives 256-Bit `QF_BV` Dual-Solver-Racing (`Z3` vs. `cvc5 --bv-sat-solver=cryptominisat`). |
   | **5. Movy (MoveBit Greybox Fuzzer)** | **8 – 12 GB RAM** | 64 KiB LCOV Edge-Coverage-Bitmaps, Live-Objekt- & Dynamic-Field-Mutation (`Table`, `Bag`, `ObjectTable`). |
   | **6. Revela Decompiler + Skry + MoveScanner** | **8 – 12 GB RAM** | Stackless Bytecode CFG-Recovery (`.mv` $\to$ AST), interprozedurale Skry-Taint-Analyse & 12 MoveScanner-Detektoren (`CAP-01`..`TIME-12`). |
   | **7. Kùzu DB + Neo4j + Sophia III + OS Reserve** | **8 – 12 GB RAM** | Eingebetteter Kùzu CPG/Dual-Graph (`kuzu_db`), Neo4j Graph-Daemon, `graphnosis.gai`, `asi_arch_memory.db` (SQLite WAL) & Linux Kernel-Puffer. |
   | **GESAMT-RAM-BEDARF (Alle 7+ Systeme aktiv)** | **108 – 120 GB RAM** | **128 GB physischer RAM bietet 8–20 GB Sicherheitsreserve gegen jeden OOM-Crash!** |

2. **8 vCPUs vs. 16 vCPUs auf Google Cloud Emerald Rapids (`c4`) / Sapphire Rapids (`c3`):**
   - **Wichtige GCP-Regel:** Bei Google Cloud haben die vordefinierten `highmem`-Maschinen immer **8 GB RAM pro vCPU**:
     - `c4-highmem-8` / `c3-highmem-8` hat standardmäßig nur **64 GB RAM** (8 vCPUs $\times$ 8 GB).
     - Um **128 GB RAM mit 8 vCPUs** zu erhalten, müsste man eine **Custom Machine mit Extended Memory** (`n2-custom-8-131072-ext` oder `c3-custom-8-131072-ext`) wählen (Extended Memory kostet bei GCP Aufpreis, und `c4` erlaubt kein Custom Extended Memory).
     - **`c4-highmem-16` (16 vCPUs, 128 GB DDR5 RAM, Intel Xeon 5th Gen Emerald Rapids)** oder **`c3-highmem-16` (16 vCPUs, 128 GB DDR5 RAM)** ist hingegen ein **regulärer Standard-Maschinentyp mit exakt 128 GB RAM!**
   - **Fazit zur CPU-Wahl:**
     - **Option A (Empfohlenes Optimum): `c4-highmem-16` (oder `c3-highmem-16`) mit 16 vCPUs & 128 GB DDR5 RAM:** Damit haben Belobog (4 Kerne), Z3/cvc5 + Sui Prover (4 Kerne), Movy (2 Kerne), Revela/Skry/MoveScanner (2 Kerne), PARALLAX/`sui-fork` (2 Kerne) und Kùzu/Neo4j/OS (2 Kerne) **jeweils eigene physische Threads ohne CPU-Stau**.
     - **Option B (Falls strikt 8 vCPUs + 128 GB RAM gewünscht): Custom `8 vCPUs / 128 GB RAM`:** Funktioniert ebenfalls stabil, **wenn wir die Frameworks wie von dir geplant nacheinander / gestaffelt (Staged Bring-Up) oder mit CPU-Pinning (`AllowedCPUs`) betreiben**, sodass Belobog (4 vCPUs) und die Verifizierer (4 vCPUs) sich nicht gegenseitig ausbremsen.

---

### 1.2 Welches Linux / Ubuntu Image ist für uns am besten?
**Kanonische Empfehlung: `Ubuntu 24.04 LTS (Noble Numbat) x86_64`**
- **GCP Image-Parameter:**
  - **Image Family:** `ubuntu-2404-lts-amd64`
  - **Image Project:** `ubuntu-os-cloud`
  - **Architektur:** `x86_64` (zwingend für Intel Emerald Rapids AVX-512, Boogie/.NET 8, Z3, cvc5 und vorkompilierte Sui-Binaries)

**Warum Ubuntu 24.04 LTS (`ubuntu-2404-lts-amd64`) allen anderen Images (Debian 12, Ubuntu 22.04, Rocky Linux) überlegen ist:**
1. **Linux Kernel 6.8+ (HWE):** Volle native Unterstützung für **Intel 5th Gen Xeon Emerald Rapids (`c4`)**, **Google Hyperdisk Balanced/Extreme (NVMe)** und **gVNIC** (50–100 Gbit/s Netzwerkdurchsatz für S3-Checkpoint-Downloads).
2. **Moderne `glibc 2.39` & `libssl3t64`:** Vorkompilierte Binaries von `sui` (`1.82.3+`), `sui-prover`, `z3` (`4.13+`) und `cvc5` laufen sofort ohne `GLIBC_2.38 not found`-Fehler.
3. **Natives `.NET 8.0` (`dotnet-sdk-8.0`) direkt in Ubuntu `apt`:** Der Asymptotic `sui-prover` benötigt **Boogie** (`.NET 8.0`). Unter Ubuntu 24.04 reicht ein einziges `apt-get install -y dotnet-sdk-8.0` (kein fehleranfälliges Fremd-Repository nötig).
4. **Natives `clang-18`, `llvm-18-dev`, `librocksdb-dev`, `libmdbx` & `python3.12`:** Erlaubt das kompromisslose Kompilieren von `belobog` (inkl. `belobog-fork` MDBX), `revela`, `movy` und `sui-fork` mit LTO (`lto = "thin"`) und AVX-512.

---

### 1.3 Festplatten- & RAM-Disk-Layout für die neue VM (Nie wieder „SSD voll“!)
Damit weder `target/` (~25 GB beim Rust-Release-Build) noch Caches jemals die Platte füllen:
1. **Boot-Disk (`/dev/nvme0n1` $\to$ `/`):** **`50 GB` Hyperdisk Balanced** (mit `ubuntu-2404-lts-amd64`). Hält OS, `/root/.cargo`, `.dotnet`, Docker/Neo4j-Binaries und System-Logs.
2. **Daten-SSD (`/dev/nvme0n2` $\to$ `/mnt/disks/shadow-data`):** **`200 GB` (oder `250 GB`) Hyperdisk Balanced** (`3.000–10.000 IOPS`, `noatime`).
   - `/mnt/disks/shadow-data/Shadow1` (Git-Workspace + Rust `target/` Build-Cache)
   - `/mnt/disks/shadow-data/mdbx_fork_339738000` (Belobog nativer `--fork-db` MDBX-Store)
   - `/mnt/disks/shadow-data/mdbx_cache_onchain` & `mdbx_cache_src1..3` (Belobog `--cache-db`)
   - `/mnt/disks/shadow-data/belobog_runs/` (Queues, Crashes, kompakte `eval.json`)
   - `/mnt/disks/shadow-data/databases/` (`kuzu_db`, `kuzu_cpg.db`, `asi_arch_memory.db`, `graphnosis.gai`, `neo4j_data`)
3. **RAM-Disk (`/dev/shm`):** **`32 GB` tmpfs** (in `/etc/fstab`: `tmpfs /dev/shm tmpfs defaults,size=32G 0 0`).
   - Hält heiße SMT-LIB2-Beweisdateien (`QF_BV` 256) für das Z3/cvc5-Racing sowie den schnellen RPC/GraphQL-Prewarm-Cache.

---

## 2. Belobog (ISSTA'26) Nativ mit GraphQL & MDBX Betreiben (Kein 40-GB-JSONL-Bloat, 0 Datenverlust!)

Dein Hinweis zu **Belobog + GraphQL statt riesiger JSON-Dateien** trifft den Kern der Belobog-Architektur in [`external_frameworks/belobog/crates/`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/):

### 2.1 Wie Belobog nativ GraphQL und MDBX nutzt
Belobog besitzt im Crate [`belobog-fork`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/src/lib.rs) drei native Hochleistungs-Backends, die **keine** fragilen JSON-Shims benötigen:

1. **Natives Sui GraphQL Backend ([`crates/belobog-fork/src/graphql.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/src/graphql.rs#L476-L1094)):**
   - `GraphQlDatabase::new_mystens(checkpoint)` verbindet sich nativ per GraphQL (`cynic` Schema [`schema.graphql`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/schema.graphql)) mit `https://graphql.mainnet.sui.io/graphql` (bzw. jedem Sui GraphQL Endpoint).
   - Es lädt vollautomatisch exakt zum historischen Checkpoint (`339738000`):
     - `multiGetObjects(keys: [{ address, atCheckpoint: 339738000 }])` $\to$ liefert exakte `objectBcs`-Pakete (`0x1`, `0x2`, `0x3`, `0xdee9`, Cetus, NAVI, Suilend, Scallop) und Shared Objects ohne Versions-Mismatch!
     - `address.dynamicFields(checkpoint: 339738000)` $\to$ traversiert `0x2::table::Table`, `Bag` und `ObjectTable` live via GraphQL (`ChildObjectResolver::read_child_object`).
     - `multiGetEpochs` $\to$ holt `protocolVersion` und `referenceGasPrice` für den Checkpoint.

2. **Natives MDBX Cache-Backend ([`crates/belobog-fork/src/file.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/src/file.rs#L64-L120)):**
   - Wenn Belobog mit `--cache-db /mnt/disks/shadow-data/mdbx_cache_onchain` gestartet wird, legt `MDBXCachedStore` eine **Memory-Mapped MDBX-Datenbank** (bis 128 GB virtuelle Geometrie, Zstd-BCS-komprimiert) vor die `GraphQlDatabase`.
   - Jedes einmal per GraphQL zum Checkpoint `339738000` geladene Objekt, Dynamic Field und Systempaket (`0x1`, `0x2`, `0x3`, `0x6`) wird dauerhaft in 3 MDBX-Tabellen (`ObjectTable`, `ObjectVersionTable`, `ObjectResolverTable`) gespeichert. Ab dem 2. Zugriff erfolgt der Lookup in **Nanosekunden direkt aus dem RAM (mmap)** ohne Netzwerk-Call!

3. **Natives `belobog fork` CLI-Kommando ([`crates/belobog-fork/src/fork.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/src/fork.rs#L43-L205) & [`db.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog-fork/src/db.rs#L50-L154)):**
   - Belobog hat ein eigenes Subkommando `belobog fork --db <pfad> --target 339738000`, das Checkpoints von `https://checkpoints.mainnet.sui.io` und S3-Snapshots (`https://formal-snapshot.mainnet.sui.io`) direkt in eine typ-indizierte MDBX-Datenbank (`ObjectForkDatabase`, Flag `--fork-db`) importiert.

### 2.2 Warum `eval.jsonl` 39,3 GB groß wurde – und wie wir Milliarden Seeds verlustfrei ohne Drosselung erfassen!
- **Die Ursache in [`crates/belobog/src/metrics.rs` (Zeile 21–25 & 70–78)](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/metrics.rs#L21-L78):**
  ```rust
  pub struct FunctionCoverage {
      pub bytecode: Option<Vec<Bytecode>>, // <-- HIER LAG DER FEHLER!
      pub coverage: BTreeSet<u16>,
  }
  ```
  Bei `metric.append_jsonl("eval.jsonl")` hat Belobog alle 5 Zyklen nicht nur die Zähler (`seeds_counts`, `cycle`, `coverage`), sondern **jedes Mal den kompletten statischen Move-Bytecode aller Funktionen** als riesiges JSON-Array in eine neue Zeile kopiert ($33.110 \text{ Zyklen} \times 1,2 \text{ MB Bytecode} = 39,3 \text{ GB}$!).
- **Die saubere Lösung (0 Drosselung der Fuzzer-Queue, 100 % Echtzeit-Wissen über Milliarden Seeds & alle Funde):**
  1. **In [`metrics.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/metrics.rs#L23):** Wir setzen `#[serde(skip_serializing)]` auf `pub bytecode: Option<Vec<Bytecode>>`. Der statische Bytecode bleibt im RAM für die Coverage-Berechnung aktiv, wird aber beim Metrik-Schreiben nicht mehr 30.000-mal dupliziert. Eine Metrik-Zeile schrumpft damit von **1,2 MB auf ~2 KB (Faktor 600 kleiner!)**.
  2. **In [`operations/fuzz.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/operations/fuzz.rs#L269-L295):** In `FuzzTargets::Onchain::setup` rufen wir vor der Zielpaket-Analyse explizit `state.fuzz_state_mut().register_system_packages(rpc, &executor.db).await?` auf. Dadurch sind `0x1` (`move-stdlib`), `0x2` (`sui-framework`), `0x3` (`sui-system`) und `0x6` (`Clock`) in MDBX garantiert synchron zum Checkpoint `339738000` – der `MISSING_DEPENDENCY`-Fehler auf `0x2::object` (`FunctionHandle 2`) ist damit konstruktiv ausgeschlossen!
  3. **Echtzeit-Telemetrie-Stream nach SQLite WAL / Kùzu / BigQuery:**
     - Alle `crashes/*.json` (Funde), neuen `queue/*.json` (interessante Pfad-Seeds) und `eval.json`-Metriken (`seeds_counts`, `instructions_sum`, `cycle`, `api_coverage`, `vulnerabilities`) werden kontinuierlich in unsere lokale Datenbank (`asi_arch_memory.db` / `kuzu_db`) und per Streaming-Insert in BigQuery (`shadow-9cd16.shadow_asi_arch`) gespiegelt.

---

## 3. Vollständige Architektur aller 7+ Frameworks (inkl. Skry) & Ihre Custom-Erweiterungen

Auf der neuen 128-GB-VM installieren und starten wir die Frameworks **sauber nacheinander (Staged Bring-Up)** in einer einzigen konsistenten Verzeichnisstruktur unter `/mnt/disks/shadow-data/`:

| Nr. | Framework | Pfad / Binary | Unsere Custom-Erweiterungen & Aufgaben im Unified Mesh |
| :--- | :--- | :--- | :--- |
| **1** | **Belobog (ISSTA'26 Concolic Fuzzer)** | `/usr/local/bin/belobog` ([`external_frameworks/belobog`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog)) | • **Typ- & Ability-Graph ($V_T \cup V_F, E$)** + Hot-Potato-Bijektion.<br>• **7 Custom-Patches aktiv:** (1) [`object_sampler.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/object_sampler.rs) Dynamic-Field/Table-Harvester, (2) [`flash.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/flash.rs) DeepBook v3 Flash-Loans, (3) [`sequence.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/mutators/sequence.rs) PTB-Receipt-Chaining, (4) [`solver.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/solver.rs) 16 GB Z3-Arena & 2.500 ms adaptives Timeout, (5) [`concolic.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/concolic.rs) 256-Bit `QF_BV` Bitmasken-Tracking (`bvand`/`bvor`/`bvxor`), (6) [`meta.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/meta.rs) Systempaket-Sync (`0x1`..`0x6`), (7) [`unused_const.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/oracles/unused_const.rs) Safe-Unwrap. |
| **2** | **Movy (MoveBit Greybox Fuzzer)** | `/usr/local/bin/movy` (`external_frameworks/movy`) | • High-Throughput Greybox-Fuzzing (~5.000 PTBs/s) mit 64 KiB LCOV Bitmap.<br>• Stateful Live-Objekt-Mutation & Oracles für Rounding/Precision-Loss. |
| **3** | **Asymptotic Sui Move Prover (`sui-prover`)** | `/usr/local/bin/sui-prover` (`external_frameworks/sui-prover`) | • **Move 2024** formale Verifikation über `specs/`-Schwesterpakete mit `#[ext(spec(prove))]` / `#[mode(spec)]` (`requires`, `ensures`, `asserts`, `old`).<br>• Übersetzt Move-Bytecode $\to$ **Boogie IVL** (.NET 8) $\to$ **Z3 SMT**. Asynchrone/parallele Ausführung über `--Concurrency`. |
| **4** | **Certora Sui Prover (`CVLM`)** | `cvlm` / Move Rules | • Regelbasierte Invarianten direkt in Move (`cvlm::manifest::rule`, `cvlm_assert!`) für Flash-Loan-Solvenz und Erhaltungssätze ($\sum \text{Assets} \ge \sum \text{Shares}$). |
| **5** | **Natives Z3 (`4.13+`) & cvc5 (`CryptoMiniSat`)** | `/usr/local/bin/z3`, `/usr/local/bin/cvc5` | • **Warum wir Z3 & cvc5 zusätzlich nativ nutzen:** Boogie modelliert Integer standardmäßig als mathematische Ganzzahlen ($\mathbb{Z}$). Für bit-exakte 256-Bit Q64.64 Festkomma-Arithmetik (`checked_shlw`, `(val << shift) >> shift != val`, Bitmasken-Überläufe wie im \$223M Cetus-Bug) übersetzt [`z3_formal_prover.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/z3_formal_prover.py) / [`belobog_to_z3_closed_loop_bridge.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py) ungelöste Belobog-Branches direkt in **SMT-LIB2 `QF_BV` (BitVector 256)**.<br>• **Dual-Solver Racing:** Z3 (DPLL(T)) tritt gegen cvc5 mit `--bv-sat-solver=cryptominisat` ($\mathbb{F}_2$-Gauß-Elimination für XOR/Shift-Ketten) an.<br>• **Closed-Loop Feedback:** `SAT` $\to$ konkretes Gegenbeispiel direkt als High-Priority-Seed in Belobogs `queue/` injizieren; `UNSAT` $\to$ toten Ast im Concolic-Tree prunen. |
| **6** | **Revela Decompiler + Skry + MoveScanner** | `/usr/local/bin/revela`, [`combinatorics_engine.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py) | • **Revela (`revela_sui`):** Rekonstruiert aus On-Chain-Bytecode (`.mv`) lesbaren Move-AST und Stackless-CFG; erkennt bei Package-Upgrades ($V_1 \to V_2 \dots V_{18}$) fehlende `assert_version()`-Guards in alten $V_1$-Entry-Funktionen (Triplet $D2 \times D5 \times C3$).<br>• **Skry (Hybrid Static Taint + Semantic Slicing):** Interprozedurale Taint- und Capability-Provenance-Analyse über Modulgrenzen hinweg (verankert in [`combinatorics_engine.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py#L1-L35)).<br>• **MoveScanner:** Prüft alle dekompilierten Module gegen die 12 kanonischen Bytecode/CFG-Templates (`CAP-01` bis `TIME-12`), strikt gefiltert auf unsere **796 validen Triplets**. |
| **7** | **PARALLAX & `sui-fork-real`** | `/usr/local/bin/sui-fork-real` | • Deterministischer Checkpoint-Replayer auf Mainnet-State (Checkpoint `339738000`, 16 GB RocksDB Block-Cache).<br>• Berechnet für jeden Kandidaten die reale Netto-Kapital-Extraktion $E_{\text{anom}}$ vor Freigabe durch das 8-Regeln-Anti-FP-Gate. |

---

## 4. Unsere Mathematischen Modelle, der 373.740er Raum & die 4 Datenbank-Schichten

Alle mathematischen Modelle aus [`src/sui_audit_workflow/triplet_matrix_and_control.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py), [`src/sui_audit_workflow/combinatorics_engine.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py) und [`scripts/materialize_full_combinatorics_and_dual_graph_bq.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/materialize_full_combinatorics_and_dual_graph_bq.py) arbeiten Hand in Hand mit den 7+ Frameworks:

### 4.1 Die 8 Mathematischen Kernmodelle
1. **Der 373.740er Evaluationsraum (`function_defect_eval_space`):**
   $$\mathcal{E} = 12.458 \text{ reale Move-Funktionen} \times 30 \text{ Defektklassen } (A_1 \dots F_5) = 373.740 \text{ Evaluationsvektoren}$$
   Jeder Vektor besitzt ein **5D MAP-Elites Pareto-Profil** und eine **UCB1 Contextual-Bandit-Priorität**.

2. **4D-Triplet-Kombinatorik ($\binom{30}{3} = 4.060 \to 796$ fokussierte Missionen):**
   Über die 6 Berührungskanäle (*Betrag: 35, Zeit: 20, Position: 20, Objekt: 10, Berechtigung: 10, Nachricht: 1*) und die 3 kausalen Rollen (*9 Producer $\to$ 8 Propagator $\to$ 7 Monetizer*) werden aus $4.060$ Roh-Triplets exakt **$3.264$ Rausch-Kombinationen (80,39 % Noise-Reduktion)** verworfen. Es bleiben exakt **796 valide 4D-Audit-Missionen**:
   - **Tier 1 (Same-Channel):** $35 + 20 + 20 + 10 + 10 + 1 = 96$ Triplets
   - **Tier 2 (Kausalketten Producer $\to$ Propagator $\to$ Monetizer):** $300$ Triplets (angeführt von Rang #1 $E_1 \times F_2 \times F_1$ und $D_2 \times D_5 \times C_3$)
   - **Tier 3 (Cross-Protocol DeFi-Pfade):** $400$ Triplets
   - **4. Dimension:** Package-Upgrade-Diff ($V_{\text{old}} \times V_{\text{new}} \times \text{IntegrationPath} \times \text{LegacyObjects}$).

3. **Submodulare Greedy-Optimierung & UCB1 Bandit (Seed- & Missions-Selektion):**
   $$f(S \cup \{v\}) - f(S) \ge f(T \cup \{v\}) - f(T) \quad \forall S \subseteq T$$
   Maximiert die abgedeckten Programmzweige und Defektklassen unter festem Rechenbudget mit $(1 - 1/e)$-Optimalitätsgarantie, gekoppelt an UCB1:
   $$\text{UCB1}(a) = \hat{\mu}_a + c \cdot \sqrt{\frac{\ln N}{n_a}}$$

4. **Leontief Input-Output-Matrix (Cross-Protocol Kapital-Kontagion):**
   Modelliert Liquiditäts- und Flash-Loan-Flüsse zwischen NAVI, Cetus, Suilend, Scallop und DeepBook v3 als lineares System:
   $$X = (I - A)^{-1} \cdot Y$$
   Identifiziert exakte Senken-Objekte (`Reserve`, `CrossMarginPool`, `Balance<T>`), in denen sich Netto-Kapital aus mehrstufigen PTBs akkumulieren kann.

5. **Tropische $(\max, +)$-Algebra (Worst-Case Pfad- & Kaskaden-Schranken):**
   Im tropischen Semiring $(\mathbb{R} \cup \{-\infty\}, \oplus, \odot)$ mit $a \oplus b = \max(a, b)$ und $a \odot b = a + b$ werden maximale Verstärkungsfaktoren von Flash-Loan-/Liquidations-Pfaden ohne Gleitkomma-Rundungsfehler in $\mathcal{O}(V^3)$ vorberechnet, bevor Belobog oder Z3 gestartet werden.

6. **Dempster-Shafer Evidenz-Fusion (Orthogonale Multi-Framework-Bestätigung):**
   Kombiniert die Wahrscheinlichkeitsmassen $m_i$ aus unabhängigen Sensoren (Belobog Concolic, Sui Prover/Z3 SMT, Revela/Skry/MoveScanner, PARALLAX):
   $$m_{1 \oplus \dots \oplus k}(A) = \frac{1}{1 - K} \sum_{\bigcap_{i=1}^k B_i = A} \prod_{i=1}^k m_i(B_i), \quad K = \sum_{\bigcap_{i=1}^k B_i = \emptyset} \prod_{i=1}^k m_i(B_i)$$
   Ein Kandidat passiert das Gate nur, wenn mindestens 2 orthogonale Frameworks konvergierende Evidenz liefern.

7. **PARALLAX Netto-Kapital-Extraktions-Formel ($E_{\text{anom}}$) & Kelly-Allokation:**
   $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$$
   Scheidet reine Gas-/Gebühren-Artefakte und harmlose Helper-Calls (wie `0x2::balance::join`, **Regel 8** in `rust_controller/src/result_schema.rs`) mathematisch strikt aus.

8. **Absorbierende 9-Zustands-Markov-Kette (`mathematical_markov_chain_model`):**
   Übergangsmatrix $T$ über $S_0 \dots S_8$ mit Fundamentalmatrix $N = (I - Q)^{-1}$ (mittlere Absorptionsdauer: $3,53$ Schritte bzw. $4,12$ mit Retry-Loop, $\varnothing 28,4$ Min. bis zur verifizierten Entscheidung).

---

### 4.2 Unsere 4 Synchronisierten Speicher- & Graph-Schichten (Strikter Überschreibschutz!)
Alle 4 Speicherebenen bleiben unverändert erhalten und werden von der neuen 128-GB-VM direkt angebunden:

1. **Google BigQuery Data Lake (`shadow-9cd16` in `europe-west3`):**
   - Dataset `shadow_asi_arch` (69 Tabellen/Views):
     - `function_defect_eval_space`: **373.740 Zeilen**
     - `combinatorics_4060_full_space`: **4.060 Zeilen** (796 aktive Missionen + 3.264 Pruned Noise)
     - `triplet_4d_missions`: **796 Zeilen**
     - `verified_bounties`: **63 Zeilen** | `verified_invariants`: **38 Zeilen**
     - `dual_graph_nodes` & `dual_graph_edges`: Kanonischer Protocol- & Execution-Dual-Graph (`shadow_unified_dual_graph_v4`).
   - Dataset `sui_security_graph`: `graph_nodes` (**4.712 Knoten**), `graph_edges` (**4.992 Kanten**).
2. **Kùzu Embedded Property Graph (`data/memory/kuzu_db` [38,2 MB] & `kuzu_cpg.db` [15,1 MB]):**
   - Enthält alle 796 `MissionTripletNodes`, den Belobog-Typ-/Hot-Potato-Graphen und den `move-model` Stackless-Bytecode-CFG für Sub-Millisekunden-Cypher-Queries direkt auf der NVMe-SSD.
3. **Graphnosis (`data/memory/graphnosis.gai` [146.938 Bytes]) & Neo4j (`1.876 Knoten, 456 Kanten`):**
   - Topologischer Wissensanker und interprozedurale Erreichbarkeits-Graphen.
4. **Sophia III Episodisches Gedächtnis (`data/memory/asi_arch_memory.db` [1.105.920 Bytes]):**
   - SQLite WAL-Datenbank (16 Episoden, 561 Knoten), die verhindert, dass bereits widerlegte Hypothesen erneut gefuzzt werden.

---

## 5. Stufenweiser Bring-Up-Plan (Step-by-Step) auf der neuen 128-GB-VM

Anstatt alle Dienste gleichzeitig blind zu starten, bauen wir die neue 128-GB-VM in **5 kontrollierten Stufen** auf und prüfen jede Stufe mit einem harten Akzeptanztest:

### Stufe 1: OS-Basis (`Ubuntu 24.04 LTS`), NVMe-Mount (`/mnt/disks/shadow-data`) & Gold-Daten-Transfer
1. Formatieren und Mounten der 200-GB-Hyperdisk auf `/mnt/disks/shadow-data` (`ext4`, `noatime`) sowie Setzen von `/dev/shm` auf `32 GB`.
2. Installieren der System-Pakete (`clang-18`, `llvm-18-dev`, `lld-18`, `dotnet-sdk-8.0`, `librocksdb-dev`, `libzstd-dev`, `z3`, `python3.12-venv`, `rustup` 1.82+).
3. **Selektiver Read-Only-Transfer der Gold-Daten (gemäß [`docs/60_SELECTIVE_RECOVERY_MANIFEST.csv`](file:///c:/Users/User/Desktop/Shadow1/docs/60_SELECTIVE_RECOVERY_MANIFEST.csv)):**
   - Übertragen der gewachsenen Datenbanken (`asi_arch_memory.db`, `kuzu_db`, `kuzu_cpg.db`, `graphnosis.gai`, Neo4j-Dump).
   - Übertragen der aktiven Belobog-Queues von Worker 1 (`source_invariants_1..3` mit >25.500 Queue-Seeds + `heavy_multitarget` mit 89.648 Queue-Seeds) sowie der `belobog_productive_worktrees/src1..3`.

### Stufe 2: Belobog (ISSTA'26) mit allen 7 Movy-Patches, GraphQL/MDBX & ohne `eval.jsonl`-Bloat
1. In [`crates/belobog/src/metrics.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/metrics.rs#L23) `#[serde(skip_serializing)]` für `bytecode` aktivieren und in [`operations/fuzz.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/operations/fuzz.rs) `register_system_packages` für `Onchain` einschalten.
2. Einmaliger sauberer Release-Build (`cargo build --release`) auf der 200-GB-SSD.
3. Initialisieren des MDBX-Caches (`mdbx_cache_onchain`) über Belobogs natives GraphQL-Backend (`https://graphql.mainnet.sui.io/graphql`) am Checkpoint `339738000` und Vorab-Prüfung, dass `0x1`, `0x2` (`0x2::object`), `0x3` und `0x6` fehlerfrei aufgelöst werden.
4. Start der 4 Belobog-Instanzen (1x Onchain PTB + 3x Source Invariants) – **ohne** `rm -f config.json` im Supervisor-Loop!
5. **Akzeptanztest Stufe 2:** Alle 4 Instanzen zeigen steigende `cycle`- und `seeds_counts`-Werte, `0` `MISSING_DEPENDENCY`-Fehler, und die SSD wächst nicht durch `eval.jsonl`.

### Stufe 3: Asymptotic `sui-prover` (Move 2024 / Boogie) + Natives Z3 & cvc5 (`QF_BV` 256) + Closed-Loop Bridge
1. Installation von Boogie (.NET 8), `sui-prover`, `z3` (4.13+) und `cvc5` (mit CryptoMiniSat).
2. Start der bidirektionalen [`scripts/belobog_to_z3_closed_loop_bridge.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py) (lokal über `/dev/shm` statt über langsame SSH-Verbindungen zwischen getrennten VMs!).
3. **Akzeptanztest Stufe 3:** Verifikation der `specs/`-Pakete (`mutants_survived == 0`) und direkter SAT-Seed-Rückfluss nach Belobog.

### Stufe 4: Revela Decompiler + Skry (Hybrid Taint) + MoveScanner (796-Triplet-Filter)
1. Einrichten von `revela` und MoveScanner mit den 12 Detektor-Templates (`CAP-01`..`TIME-12`) sowie der Skry-Taint-Engine ([`combinatorics_engine.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py)).
2. Kopplung an die **796 Triplets** aus Kùzu / BigQuery (`triplet_4d_missions`).

### Stufe 5: PARALLAX & `sui-fork-real` (16 GB RocksDB Cache) + Live MCP Telemetry
1. Start von `sui-fork-real` auf Port 9002 mit `ROCKSDB_BLOCK_CACHE_SIZE_MB=16384` für deterministisches Replay ($E_{\text{anom}} > \tau_{\text{explainable}}$).
2. Anbindung des lokalen MCP-Servers ([`src/sui_audit_workflow/mcp_server.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py)), sodass ein einziger Aufruf (`get_live_vm_and_belobog_telemetry`) den Status aller 7+ Frameworks und Datenbanken in Echtzeit liefert.


---

## 9. Erweiterte 2025/2026 Framework-Matrix & Upstream GitHub-Quellen (Deep Research Integration)

Alle Erkenntnisse aus der aktuellen 2025/2026 Forschungs- und GitHub-Analyse sind hier dauerhaft verankert, damit auf der neuen **128 GB Emerald Rapids VM (`instance-20261104-130247`)** jedes Framework direkt aus seiner exakten Upstream-Quelle geklont und mit unseren `Shadow1`-Erweiterungen betrieben wird:

| # | Framework / Engine | Upstream GitHub / Publikation | Commit / Version | Lokaler / VM Pfad & Rolle im 128 GB Unified Mesh |
|---|---|---|---|---|
| **1** | **Belobog** (ISSTA'26 Concolic Fuzzer) | `https://github.com/abortfuzz/belobog`<br>(`https://github.com/bitslab-risk/belobog`, `arXiv:2512.02918`, Ziqiao Kong et al.) | `1838fb7` + 7 `Shadow1` Movy/Z3-Patches | [`external_frameworks/belobog`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog) (`/usr/local/bin/belobog`). Typ-Abhängigkeitsgraph $G=(V,E)$, 4 typ-geführte Mutatoren (Argument, Deletion, Insertion, Inversion), MoveVM Concolic Executor (`solver.rs`: 5.000 ms Timeout, 16 GB Z3 Arena), GraphQL (`belobog-fork/src/graphql.rs`), `--cache-db`, `--fork-db`, `--flash`, `--privilege-functions`, `--ptb-objects`, `--struct-tags`. |
| **2** | **Movy** (MoveBit / BitsLab Production Fuzzer) | `https://github.com/BitsLabSec/movy.git`<br>(`MystenLabs/sui#24706`) | `5f95c15` (`bump`) | `/mnt/disks/shadow-data/Shadow1/external_frameworks/movy`. Produktions-Rewrite & Erweiterung von Belobog: automatisches On-Chain Object- & Struct-Tag-Capturing in den Objekt-Pool $Pool_{\text{obj}}$, 64 KiB LCOV Bitmap, Magic-Number/CMP-Lookaside. |
| **3** | **Asymptotic Sui Prover** + **Lean 4 (`Charon/Aeneas`)** | `https://github.com/asymptotic-code/sui-prover`<br>(`arXiv:2610.03994`) | `v2.8.6+` (`1838fb7`) | [`external_frameworks/sui-prover`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/sui-prover) (`/usr/local/bin/sui-prover`). Isolierte `specs/`-Schwesterpakete, `#[mode(spec), ext(spec(prove, target = ...))]`, `#[ext(pure)]`, `.to_int()`, `.to_nat()`, `clone!`/`old!`, Boogie Multi-Core (`-vcsCores:4`, `--split-paths`, `--use-cvc5`) + formale Übersetzung nach **Lean 4** (`#derive_spec`) für nicht-lineare Schleifeninvarianten. |
| **4** | **Certora Sui Prover (CVLM)** | `https://github.com/Certora/cvl-move-proto`<br>(`certoraSuiProver.py` v8.5.1+) | `master` | Direkt in Move geschriebene Regeln: `public fun cvlm_manifest()`, `rule(b"...")`, `no_abort_rule(b"...")`, parametrisierte `target` + `invoker`-Regeln, Funktions-`summary(...)`, `ghost(...)`-Zustandsvariablen, `hash(...)` und `shadow(b"vec_map_shadow")`. |
| **5** | **Deduktiver Z3 / cvc5 SMT-Racer** | `https://github.com/Z3Prover/z3` (`v4.13.4`)<br>`https://github.com/cvc5/cvc5` (`v1.2.0`) | Native C++ Binaries | `/usr/local/bin/z3` & `/usr/local/bin/cvc5`. Umgeht Boogies unbeschränkte Integer-Abstraktion via [`scripts/belobog_to_z3_closed_loop_bridge.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py) mit strikter 256-Bit Bitvektor-Logik (`QF_BV`) und `cvc5 --bv-sat-solver=cryptominisat` ($\mathbb{F}_2$-Gauß-Elimination). |
| **6** | **Revela Decompiler** + **SuiGPT MAD** + **MoveScanner** | `https://github.com/verichains/sui-revela`<br>`arXiv:2410.15275v2` (SuiGPT)<br>`arXiv:2508.17964v3` (MoveScanner) | `a4b8b21` | `/usr/local/bin/revela`. Deterministisches Stackless-Bytecode-CFG-Recovery (100 % Re-Kompilierbarkeit), SuiGPT Multi-Agent Debate ($T=0, \text{seed}=123$) & MoveScanner Cross-Module Call-Graph + Resource Trajectory Tracking (63,2 ms/Modul, 12 Risiko-Templates `CAP-01`..`TIME-12`). |
| **7** | **Skry**, **Move Doctor** & **nowarp/move-fuzz** | `https://github.com/nowarp/skry`<br>`https://github.com/nowarp/move-fuzz`<br>`npx move-doctor@latest` | `main` | `tree-sitter-move`-basierte Datalog-Fakten (`--dump-facts`), Capability Graph IR (`--dump-cap-graph`), 45 Hy-eDSL-Regeln, 3-stufige LLM-Klassifikation (`economic`, `availability`) sowie `afl-ts` + 884 MetaMut-Mutatoren + `tsgen` + `multifuzz`. |
| **8** | **Knowdit**, **ReX** & **ItyFuzz (Sui Support)** | `https://github.com/Idealist17/Sui_Move_to_Knowledge_Graph`<br>`arXiv:2603.26270v2` (Knowdit)<br>`https://github.com/fuzzland/ityfuzz` | Juli 2026 | Bipartiter DeFi-zu-Schwachstellen-Wissensgraph ($U_{\text{DeFi}} \leftrightarrow V_{\text{Vuln}}$) + 4-Phasen-Agenten-Workflow (Spec Generator $\to$ PoC Synthesizer $\to$ Fuzz/Test Executor $\to$ Finding Reflector). |
| **9** | **PARALLAX & `sui-fork` (`wtdcode/sui`)** | `https://github.com/wtdcode/sui` (`sota-fullspeed`) | `sota-fullspeed` | `/usr/local/bin/sui-fork-real` (Port 9000 / 9002). RocksDB/MDBX Mainnet State-Forking (Checkpoint `339738000` / `340259494`) & PARALLAX Netto-Kapital-Extraktionsbeweis ($E_{\text{anom}} > \tau_{\text{explainable}}$). |
| **10** | **Sophia „System 3“** + **KùzuDB v0.11.3** + **Cognee v1.6.0** | `arXiv:2512.18202` (Sophia)<br>`https://github.com/kuzudb/kuzu`<br>`https://github.com/topoteretes/cognee` | `v0.11.3+` / `v1.6.0+` | Persistent-POMDP Meta-Kognition $H = \langle S, O, A_1, T, \Omega, R^{\text{ext}}, \gamma, (\pi_1, \pi_2, \pi_3), D \rangle$ mit hybrider Belohnung $R_t = R_t^{\text{ext}} + \beta R_t^{\text{int}}$, KùzuDB CSR + WCOJ (Worst-Case Optimal Joins) + Factorized Intermediate Results + NaviX HNSW & Cognee GLiNER-Ontologie. |

---

## 10. Die 2 kritischen Belobog-Code-Fixes (vor dem Kompilieren auf der neuen VM bereits lokal in `Shadow1` eingespielt)

1. **[`external_frameworks/belobog/crates/belobog/src/metrics.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/metrics.rs#L21-L26) — Verhindert das 39,3 GB `eval.jsonl` Disk-Bloat-Problem:**
   - Durch `#[serde(skip_serializing)]` über `pub bytecode: Option<Vec<Bytecode>>` in `FunctionCoverage` werden bei jedem 5-Zyklen-Intervall nur noch die getroffenen PC-Offsets (`coverage: BTreeSet<u16>`) serialisiert, nicht mehr der gesamte statische Move-Bytecode jedes Moduls. Dadurch schrumpft `eval.jsonl` bei 33.000 Zyklen von **39,3 GB** auf **< 50 MB**!
2. **[`external_frameworks/belobog/crates/belobog/src/operations/fuzz.rs`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog/crates/belobog/src/operations/fuzz.rs#L194-L275) — Verhindert `MISSING_DEPENDENCY` auf `0x2::object` (`FunctionHandle 2`) im Onchain-Fuzzer:**
   - Sowohl in `FuzzTargets::Source` als auch in `FuzzTargets::Onchain` wird nun vor dem Laden der Ziel-Packages explizit `state.fuzz_state_mut().register_system_packages(rpc, &executor.db).await?;` und `state.fuzz_state_mut().register_sui_objects(&executor.db).await?;` aufgerufen, sodass `0x1`, `0x2`, `0x3` und `0x6` garantiert in `state.packages` registriert sind.

---

## 11. Antigravity Plattform-Härtung (aus Abschnitt 1 des Deep Research Reports)

Um sicherzustellen, dass Gemini 4 Argon in Antigravity niemals Regeln abschneidet oder bei langen Cloud-/Solver-Aufrufen abbricht:
- **Regel-Budget (`< 20.000` Tokens gesamt, `< 24 KB` pro Datei):** Alle Regeldateien (`AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`) bleiben strikt unter 24 KB (aktuell `AGENTS.md` = 9,8 KB, `GEMINI.md` = 2,2 KB). Tiefe Architektur-Tabellen liegen in [`docs/62_MASTER_128GB_EMERALD_VM_ALL_FRAMEWORKS_GRAPHQL_AND_MATH_BIBLE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/62_MASTER_128GB_EMERALD_VM_ALL_FRAMEWORKS_GRAPHQL_AND_MATH_BIBLE.md) und werden gezielt geladen.
- **Subagenten-Disziplin:** Alle Web-/GitHub-Recherchen, VM-Operationen und schweren Analysen werden an spezialisierte Subagenten (`Model: "flash"`) delegiert.


---

## 12. Die 10 Internen Oracles von Belobog (`crates/belobog/src/oracles/`) & Warum `-n` (`--no-builtin-oracles`) STRIKT VERBOTEN ist

Belobog wertet jeden Ausführungs-Trace über ein erweiterbares `OracleTuple<S>` aus. Jedes der **10 nativen Oracles** implementiert das Trait `Oracle<S>` mit zwei Hooks:
1. `event(...)`: Wird vor/nach einzelnen Move-VM-Bytecodes ausgelöst (`TraceEvent::BeforeInstruction`, `TraceEvent::AfterInstruction`).
2. `done_execution(...)`: Wird nach Abschluss des gesamten Programmable Transaction Blocks (PTB) ausgelöst und prüft mutierte Objekt-Salden, Gas-Kosten und globale Modul-Zustände.

| # | Belobog Internes Oracle (`crates/belobog/src/oracles/`) | Hook | Mathematische / Semantische Trigger-Logik & Bug-Klasse |
| :--- | :--- | :--- | :--- |
| **1** | **`ProceedsOracle` (`proceeds.rs`)** | `done_execution` | **DeFi Arbitrary Profit / Capital Drain:** Extrahiert alle Saldenänderungen via `get_balance_changes_from_effect`. Gilt $\forall c \in \text{BalanceChanges}: \text{amount}(c) \ge 0 \land \exists c^*: \text{amount}(c^*) > 0$ für den Angreifer (ohne Gegenleistung, exkl. Gas), feuert `(ExitKind::Crash, "Positive proceeds detected")`. |
| **2** | **`OverflowOracle` (`overflow.rs`)** | `event` (`Bytecode::Shl`) | **Integer & Bit-Shift Overflow:** Prüft Operanden (`lhs`, `rhs`) direkt auf dem VM-Stack (`overflowing_shl(rhs).1` für `u8`..`u128` bzw. `(lhs << rhs) < lhs` für `u256`). Feuert `(ExitKind::Crash, "Overflow detected")`. |
| **3** | **`PrecisionLossOracle` (`precision_loss.rs`)** | `event` (`Bytecode::Mul`) | **Divide-Before-Multiply Rundungs-Exploits:** Traversiert den symbolischen Z3-AST auf dem `symbol_stack` (`contains_division(expr)`). Fließt eine Division (`Bytecode::Div`) direkt ohne Skalierung in eine Multiplikation, feuert `(ExitKind::Crash, "Precision loss (divide before multiply)")`. |
| **4** | **`InfiniteLoopOracle` (`infinite_loop.rs`)** | `event` (`BrFalse`/`BrTrue`) & `done_execution` | **Liveness Abort / HamsterWheel DoS:** Zählt Iterationen pro `(module, function, pc)` Branch-Condition-Hash ($\ge 1.000$ identische Auswertungen ohne Zustandsänderung) sowie statische Loop-CFG-Analyse. |
| **5** | **`BoolJudgementOracle` (`bool_judgement.rs`)** | `event` (`Eq`..`Ge`) | **Tautologische / Invariante Vergleiche:** Erkennt Vergleiche ohne symbolische Variablen (`int_has_variable == false`) oder redundante Bool-Konstanten, die auf fehlerhafte Access-Control-/Logik-Guards hinweisen. |
| **6** | **`TypeConversionOracle` (`type_conversion.rs`)** | `event` & `done_execution` | **Truncation & Fehlerhafte Downcasts:** Prüft `Bytecode::CastU8`..`CastU256` auf Werteverlust ohne vorherige Range-Assertions. |
| **7** | **`UncheckedReturnOracle` (`unchecked_return.rs`)** | `done_execution` | **Ignorierte Rückgabewerte / Ungeprüfte Capabilities:** Statische Stackless-Bytecode-Analyse auf verworfene Funktionsrückgaben (`[STATIC] Unchecked return value`). |
| **8** | **`UnusedConstOracle` (`unused_const.rs`)** | `done_execution` | **Tote Sicherheitsschwellen & Konstanten:** Deserialisiert den Constant-Pool des Moduls und meldet ungenutzte Sicherheits-Limits oder Oracle-Adressen. |
| **9** | **`UnusedPrivateFunOracle` (`unused_private_fun.rs`)** | `done_execution` | **Nicht aufgerufene interne Prüf-Funktionen:** Call-Graph-Analyse auf private Sanitizer-/Check-Funktionen, die von keinem Public-Entrypoint erreicht werden. |
| **10** | **`UnusedStructOracle` (`unused_struct.rs`)** | `done_execution` | **Verwaiste Capabilities & Struct-Leaks:** Erkennt definierte Struct-Typen (`AdminCap`, Witness-Typen), die niemals instanziiert oder geprüft werden. |

> [!CAUTION]
> **WARUM `-n` (`--no-builtin-oracles`) IM START-SKRIPT STRIKT VERBOTEN IST:**
> In `crates/belobog/src/oracles/mod.rs` ist jedes Oracle in `CouldDisabledOralce<O, S>` gewrappt. Wenn `-n` übergeben wird, ist `self.disabled == true`, wodurch **alle 10 Oracles immer `Ok((ExitKind::Ok, Vec::new()))` zurückgeben**! Deshalb darf `belobog fuzz` **NIEMALS** mit `-n` gestartet werden!

---

## 13. Movy (`BitsLabSec/movy`) Interne Oracles & Vollständige CLI-Subcommands

- **Interne Oracles (`crates/movy-fuzz/src/oracles/sui/`):**
  1. **`TypedBugOracle` (`typed_bug.rs`):** Fängt explizite Invarianten-Verletzungen über den Abort-Code `TYPED_BUG_ABORT_CODE = 19260817` (`assert!(cond, 19260817)`) sowie über das Move-Event `oracle::Crash` (`Severity::Critical`) ab.
  2. **`ProceedsOracle`**, **`OverflowOracle`**, **`PrecisionLossOracle`**, **`BoolJudgementOracle`**, **`TypeConversionOracle`**, **`InfiniteLoopOracle`**.
- **Vollständige Movy CLI-Subcommands:**
  - `movy sui test`: Forge-artiger Test-Runner für `test_*`- und `invariant_*`-Funktionen mit `movy_init(deployer, attacker)`.
  - `movy sui fuzz` & `movy sui fuzz-one`: Vollständiger On-Chain- und Source-Concolic/Greybox-Fuzzer.
  - `movy sui trace`: Führt Transaktionen gegen einen State-Fork aus und gibt den kompletten Execution-Tree über `TreeTracer` aus.
  - `movy sui deploy` & `movy sui replay`: Szenario-Deployment und Crash-Corpus-Replay.
  - `movy sui static-analysis`: Statischer AST- & Data-Flow-Scanner.
  - `movy analysis call-graph`, `movy analysis type-graph` & `movy analysis export-repo-info` *(wichtig: `analysis`, niemals `sui export-repo-info`!)*.

---

## 14. End-to-End Pipeline-Optimierung auf `instance-20261104-130247`: 12-vCPU / 96-GB-RAM Prozess-Matrix, Movy Autonomous Combinatorics (`4.096 -> 373.740 -> 796 -> S0..S8`) & Cloud Run AI Studio Gateway (`05.11.2026`)

### 14.1 Vollständige Kopplung von `Movy v0.0.4` (`M-1`..`M-7`) mit den 4 Mathematischen Räumen
Im aktualisierten [`rust_controller`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs) ([`property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs), [`framework_adapters.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs), [`search_planner.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs)) steuert der `SearchPlanner` **Movy v0.0.4 als primären autonomen Motor** über:
1. **$\Omega_{4\text{D}} = 16 \times 16 \times 16 = 4.096$ Basiszustände** ($\mathcal{S}_{\text{Object}} \times \mathcal{T}_{\text{PTB}} \times \mathcal{A}_{\text{Arith}} \times \mathcal{V}_{\text{Upgrade}}$ + `D1–D12` + `C1–C8`),
2. **$373.740$ gespiegelte Funktions-Defekt-Vektoren** (`12.458 Funktionen × 30 Defektklassen` in BigQuery `shadow-9cd16-513712.shadow_asi_arch.function_defect_eval_space` und lokal in `data/corpus/function_defect_eval_space_373740.jsonl.gz`),
3. **$796$ fokussierte Multi-Defekt-Triplets** (`96` Tier-1 Same-Channel + `300` Tier-2 Kausalketten `Producer -> Propagator -> Monetizer` + `400` Tier-3 Cross-Protocol DeFi-Pfade),
4. **9-Zustands-Markov-Kette ($S_0 \dots S_8$, $\mathbb{E}[T \mid S_0] = 3{,}53$ PTB-Schritte)**, **10 Micro-Drain-Akkumulationsmetriken ($\mathbf{M} \in \mathbb{R}^{10}$) über 5 Zeitfenster ($W_1 \dots W_5$)**, **8 Mathemodelle (`M1–M8` / `P1–P8` / `W1–W10` inkl. Oracle-Lag $\text{netto} = N(\sigma\sqrt{\tau}-f)$)** und **82 Domänenmuster (`DOM-001`..`DOM-082`)**.

### 14.2 12-vCPU & 96-GB-RAM Prozess- & Speicher-Allokation (Volle Kraft ohne CPU-/I/O-Blockade)
- **vCPU 0–5 (6 Kerne, `18–24 GiB` RAM):** **6 parallele `Movy v0.0.4` Instanzen** über alle 6 DeFi-Protokolle (`deepbook`, `scallop_protocol`, `cetus_clmm`, `navi_prime`, `suilend`, `x_oracle`) und deren Cross-Protokoll-Kombinationen mit autonomem GraphQL-Pull (`-g`), Flashloan-Verstärker (`-f`), vendored Z3 (`M-7`), `--object-mapping`, `--test-ty` und `movy_pre_*/post_*` Orakeln am Live-Checkpoint `341905794` (`:9005`) und Gold-Checkpoint `339738000` (`:9002`).
- **vCPU 6–9 (4 Kerne, `16–24 GiB` RAM):** **4 parallele `Belobog` Instanzen** (`onchain_defi_ptb`, `source_cetus_clmm`, `source_navi`, `heavy_multitarget`) mit Memory-Mapped MDBX (`--cache-db`, `--fork-db`) in `/dev/shm` und allen 10 internen Oracles (ohne `-n`).
- **vCPU 10 (1 Kern, `16 GiB` RAM):** **Dual-Solver SMT Racing (`Z3 4.11.2/4.13.4` + `cvc5 1.1.2/1.2.0 --bv-sat-solver=cryptominisat`) + `sui-prover` + `Revela/Skry`** für 256-Bit `QF_BV` Guard-Inversion und als unabhängiger **2. Zeuge ($E_2$)** für Gate B ($93{,}46\%$).
- **vCPU 11 (1 Kern, `16–20 GiB` RAM):** **`sui-fork-real` (`:9002` & `:9005` mit `ROCKSDB_BLOCK_CACHE_SIZE_MB=16384`) + `shadow-rust-controller` + `Kùzu` + `Neo4j (:7687)` + `Prometheus (:9090/:9101)` + `Ops Agent`** mit direkter Synchronisation in **Cloud Spanner (`shadow1/shadow_unified_graph`)**, **BigQuery (`shadow_asi_arch`)** und das **Cloud Run AI Studio Gateway** (über VPC `10.156.0.2`, Vertex AI RAG Engine, `CachedContent` Context Cache und Developer Connect GitHub).

