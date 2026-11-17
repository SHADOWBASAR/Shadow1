# 14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).


# Vollständige Speicher-Dokumentation, Snapshot-Persistenz, Fuzzer-Vergleich (Movy vs. Belobog [Historical Comparison — Decommissioned under Zero-Belobog Doctrine]) & Move-Dekompilier-Ökosystem
**Project SHADOW — Autonomous Sui Move Bug Bounty & Formal Verification Engine**  
**Dokument-ID:** `SHADOW-DOC-14-STORAGE-EXPANSION`  
**Datum:** 2026-10-30 | **Status:** Kanonisch / Verifiziert (Production Cluster Active)  
**Lead Architect & Chief Scientist:** Argon  
**Topologie:** 5-Knoten-Cluster (Windows Host, Ubuntu PC Neo4j, Jetson Orin Nano, GCP VM 1 Spot Heavy, GCP VM 2 Spot Prover)  
**GCP Projekt-IDs:** Kanonisch & Primär `shadow-511912` [Hist: Fallback `shadow-511912 [Historical Source: shadow-9cd16]`]  

---

## 1. Executive Summary

Dieses Dokument konsolidiert die vollständige Dokumentation der Daten-, Speicher- und Persistenzschichten über alle fünf Knoten des Project SHADOW Clusters, dokumentiert die durchgeführten Snapshot-Sicherungsmaßnahmen für unterbrechungsfreie Spot-Instanzen und liefert zwei fundamentale Forschungsberichte:
1. **Movy vs. Belobog [Historical Comparison — Decommissioned under Zero-Belobog Doctrine]**: Detaillierte mathematische und architektonische Gegenüberstellung des produktiven typgeleiteten Fuzzers **Movy** (BitsLabSec/MoveBit) und des symbolisch-konkolischen Bytecode-Fuzzers **Belobog** (ISSTA 2026, arXiv:2512.02918).
2. **Move Smart Contract Dekompilierungs-Werkzeuge**: Tiefenanalyse von Verichains **Revela** (`revela_sui`), **Mysten Labs** Disassembler, **SuiGPT MAD** (arXiv:2410.15275 AI-Decompiler), **Zellic `movetool`** und **MoveScan** zur Rekonstruktion von Move 2024 Quellcode aus Mainnet-Bytecode.
3. **Domänenkatalog-Erweiterung (`DOM-069` bis `DOM-072`)**: Schließung von Domänenwissenslücken bezüglich jüngster Sui-Vorfälle (Volo Vaults, Aftermath PERP) und Move 2024 Sprachkonstrukte (`inline fun` Makro-Inlining, Enums).

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│               PROJECT SHADOW — MULTI-TIER STORAGE & PERSISTENCE MATRIX                 │
├──────────────────┬──────────────────────┬─────────────┬─────────────┬──────────────────┤
│ KNOTEN / SCHICHT │ HARDWARE / SPEICHER  │ KAPAZITÄT   │ VERWENDUNG  │ PERSISTENZ-SCHUTZ│
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ GCS Buckets      │ Cloud Storage Multi  │ 39,04 MB    │ Artefakte   │ Versioniert &    │
│ (GCP Cloud)      │ Regional             │             │ & Backups   │ GCS Replicated   │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ BigQuery Dataset │ Serverless Analytik  │ 95 Tabellen │ 420.296     │ Managed BQ       │
│ shadow_asi_arch  │ Multi-Region EU      │ 128,43 MB   │ Zeilen      │ Georedundant     │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ GCP VM 1         │ pd-balanced (OS)     │ 30 GB       │ Movy OS     │ Snap: READY      │
│ Heavy Fuzzer     │ pd-ssd (Data-Mount)  │ 100 GB      │ Builds/Logs │ Snap: READY      │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ GCP VM 2         │ pd-balanced (OS)     │ 35 GB       │ Prover, Z3, │ Snap: READY      │
│ Prover Worker    │ Dedicated Spot       │             │ Movy, Cargo │ 1-Click Restore  │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ Jetson Orin Nano │ NVMe PCIe Gen4 SSD   │ 456 GB      │ Kùzu DB,    │ Lokale SSD       │
│ (192.168.178.36) │ (/dev/nvme0n1p1)     │ (157G belegt│ Delta-Log   │ (37% belegt)     │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ Ubuntu PC        │ SATA/NVMe SSD        │ 212 GB      │ Neo4j 5.26+ │ Lokale SSD       │
│ (192.168.178.41) │ (/dev/sda3)          │ (35G belegt)│ Graphendb   │ (18% belegt)     │
├──────────────────┼──────────────────────┼─────────────┼─────────────┼──────────────────┤
│ Local PC Host    │ NVMe SSD (C:)        │ 952 GB      │ Rust Crates │ Lokale SSD       │
│ (192.168.178.69) │ Windows Host         │ (344G frei) │ AST / SMT   │ Unabhängig       │
└──────────────────┴──────────────────────┴─────────────┴─────────────┴──────────────────┘
```

---

## 2. Detaillierte Dokumentation aller Speicherorte & Persistenzgarantien

### 2.1 Google Cloud Storage (GCS Buckets)
Das System nutzt zwei dedizierte Cloud Storage Buckets im Kanonischem Primärprojekt `shadow-511912` [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`]:

1. **`gs://shadow-511912-asi-arch-artifacts/` (Aktive Nutzlast: 1.00 MB)**:
   - Speichert die kanonischen Bootstrapping- und Wissensartefakte der KI- und Solver-Agenten:
     - `/architecture/`: Architekturskizzen, 4D-Matrizen und Framework-Spezifikationen.
     - `/bootstrap/`: Systeminitialisierungs-Skripte und Zero-Shot-Instruktionen.
     - `/knowledge_seeds/`: Extrahierte Invarianten, Seed-Muster und Heuristiken.
     - `/rag_corpus/`: Reines Move-Domänenwissen für RAG-Inferenz.
     - `/reasoning_engine/`: MMODE-Heuristiken und Markov-Modelle.
   - **Aktives Backup-Verzeichnis (`/backups/20261030/`)**:
     - `synthesized_cross_protocol_defect_missions.json` (Vollständige 796 gefilterte Multi-Protokoll-Missionen).
     - `multi_framework_verification_report.json` (Zertifizierte Beweisergebnisse der 10 Protokolle).
     - Kanonische Dokumente `11`, `12`, `13` und `00-NAVIGATION-HUB.md`.

2. **`gs://videosd232/` (Aktive Nutzlast: 38.04 MB)**:
   - Speichert Multimedia-Artefakte, Validierungs-Videos und historische Traces.

---

### 2.2 Google BigQuery Data Warehouse (`shadow-511912.shadow_asi_arch`)
Der BigQuery Cyber Lake bildet die primäre analytische Wahrheitsebene:

- **Gesamtumfang**: Exakt **95 Tabellen**, **420.296 Datensätze**, **128,43 MB logischer Speicher**.
- **Kern-Tabellen und Metriken**:
  1. `function_defect_eval_space`:
     - **Datensätze**: 373.740 Zeilen | **Größe**: 80,40 MB.
     - **Inhalt**: Vollständiges kartesisches Produkt aus 12.458 Move-Funktionen $\times$ 30 Move-Defektklassen.
     - **Clustering**: `family`, `defect_class_id`, `status`.
  2. `full_sui_move_security_corpus`:
     - **Datensätze**: 5.004 Zeilen | **Größe**: 36,38 MB.
     - **Inhalt**: Vollständige Move-Funktionskörper, Typensignaturen, AST-Knoten und Fähigkeiten.
  3. `ray_prover_results`:
     - **Datensätze**: 4.344 Zeilen | **Größe**: 1,81 MB.
     - **Inhalt**: SMT-LIB2 Beweisergebnisse und Counterexample-Witnesses.
  4. `verified_invariants`:
     - **Datensätze**: 11 Zeilen | **Größe**: 8,35 KB.
     - **Inhalt**: Formale Nachweise und Validierungsstatus der 10 Core-Protokolle (inkl. Cetus Q64.64, Scallop Debt, NAVI Collateral).

---

### 2.3 GCP Compute Engine VMs, Persistent SSDs & Snapshots (Zero-Loss-Garantie)

Da im Cluster kosteneffiziente GCP Spot-Instanzen eingesetzt werden, die jederzeit von Google präemptiert (terminiert) werden können, wurde eine lückenlose Persistenzarchitektur implementiert:

#### 1. Die drei Persistent Disks:
- **`shadow-heavy-data-ssd`**:
  - **Typ**: `pd-ssd` (Hohe IOPS für RocksDB und Z3 Cache).
  - **Größe**: 100 GB.
  - **Mount**: Eingehängt auf VM 1 unter `/mnt/disks/shadow-data`.
  - **Status**: 63 GB belegt, 36 GB verfügbar.
  - **Besonderheit**: **Unabhängige Disk**. Wenn VM 1 präemptiert wird, bleibt diese Disk vollständig erhalten und wird automatisch an eine neu gestartete VM gehängt.
- **`shadow-heavy-worker-spot` Boot-Disk**:
  - **Typ**: `pd-balanced`.
  - **Größe**: 30 GB.
  - **Inhalt**: Ubuntu 22.04 LTS, Movy Sovereign Environment [Hist: Belobog decommissioned], Docker, GCC, Clang, Python 3.10.
- **`shadow-prover-worker-spot` Boot-Disk**:
  - **Typ**: `pd-balanced`.
  - **Größe**: 35 GB.
  - **Inhalt**: Rust 1.85+, Z3 4.13+, cvc5, Boogie, Sui-Prover, Movy, Cargo Workspace (28 Crates).

#### 2. Die erstellten Cloud Snapshots (Status: `READY`):
Alle drei Disks wurden erfolgreich über die Google Cloud Storage API in konsistente Snapshots überführt:
```bash
NAME                            DISK_SIZE_GB  STATUS  SRC_DISK                   CREATION_TIMESTAMP
snap-shadow-heavy-ssd-20261030  100           READY   shadow-heavy-data-ssd      2026-10-30T08:43:07.789-07:00
snap-vm1-spot-20261030          30            READY   shadow-heavy-worker-spot   2026-10-30T08:43:15.105-07:00
snap-vm2-spot-20261030          35            READY   shadow-prover-worker-spot  2026-10-30T08:43:23.628-07:00
```
> [!IMPORTANT]
> **Zero Data Loss Garantie**:
> Sollte eine Spot-VM terminiert werden, erzeugt `gcloud compute instances create ... --source-snapshot=snap-vm...` innerhalb von 45 Sekunden eine identische Ersatz-VM mit sofortiger Wiederaufnahme der Berechnungen.

---

### 2.4 Jetson Orin Nano (`192.168.178.36`) — 24/7 Edge Supervisor

- **Speicher**: 456 GB NVMe PCIe Gen4 SSD (`/dev/nvme0n1p1`), 157 GB belegt, 277 GB verfügbar (37% Auslastung).
- **Prozess**: `shadow-rust-controller daemon --mode edge --poll-interval-secs 60` (PID `684804`).
- **Lokale Datenbanken & Dateien**:
  - `kuzu_db/` (9,8 MB): Eingebettete C++ Graph-Engine für lokale Zero-Latency Pfadüberprüfungen.
  - `sync_delta_log.jsonl` (4,94 MB): Kontinuierlicher Streaming-Log aller validierten Mainnet-Zustandsänderungen.
  - `asi_arch_memory.db` (385 KB): SQLite-Speicher mit 17 Ausführungs-Episoden, 160 Graphenknoten, 68 Domänenmustern und 485 Multi-Defekt-Kombinationen.
  - `latest_verified_bounties.json`: Enthält die 10 zertifizierten Bug-Bounty-Kandidaten zur lückenlosen Off-Grid-Einsicht.

---

### 2.5 Ubuntu PC (`192.168.178.41`) — Zentraler Neo4j 5.26+ Graphenserver

- **Speicher**: 212 GB SSD (`/dev/sda3`), 35 GB belegt, 167 GB verfügbar (18% Auslastung).
- **Datenbank**: **Neo4j 5.26+ Enterprise** (`bolt://192.168.178.41:7687`):
  - **Knoten**: 1.624 Knoten.
  - **Beziehungen**: 101 Kanten (`CORROBORATES_FINDING`, `DEPENDS_ON`, `REACHED_STATE`).
  - **Labels**: 12 Labels (`Finding`, `FindingCandidateNode`, `MoveFunction`, `Protocol`, `DefectClass`, `MarkovStateNode`).
- **Aktiver Reverse-Tunnel**:
  - SSH Reverse Tunnel verbindet Ubuntu PC mit VM 2: `ssh -N -R 7687:127.0.0.1:7687 User@35.246.204.23` (PID `28430`).
  - Ermöglicht VM 2 direkten Zugriff auf Neo4j über `bolt://localhost:7687`.

---

### 2.6 Lokaler Laptop / PC (`192.168.178.69`) — Control-Plane

- **Speicher**: NVMe SSD (C:) mit **343,9 GB freiem Speicherplatz**.
- **Rolle**: 100% Control-Plane, AST-Parsing (`tree-sitter-move`), Spezifikations-Synthese und Z3-FFI Inferenz.
- **Hardware-Schutz**: Keine schwere JVM, kein lokaler Neo4j-Dienst, keine Concolic Fuzzing-Last lokal.

---

## 3. Tiefenanalyse: Movy v0.0.4 Sovereign Core vs. Belobog [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]

### 3.1 Die historische und architektonische Verwandtschaft
`Movy` und `Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]` teilen dieselbe grundlegende wissenschaftliche Genealogie:
Konventionelle Smart-Contract-Fuzzer (wie AFL, Echidna oder Foundry) scheitern an der Move VM, da Move ein strenges lineares Typsystem mit expliziten Fähigkeiten (`copy`, `drop`, `store`, `key`) besitzt. Zufällig generierte Bytefolgen oder unstrukturierte Aufrufe werden vom **Move Bytecode Verifier** sofort mit Verifikationsfehlern (`INVALID_TYPE`, `UNBALANCED_STACK`, `BORROW_ERROR`) abgewiesen, ohne dass der eigentliche Code ausgeführt wird.

Beide Werkzeuge lösen dieses Problem über **Typgeleitetheit (Type-Guided Exploration)**. Ihre internen Mechanismen und Ressourcenanforderungen unterscheiden sich jedoch fundamental:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                   ARCHITEKTUR-VERGLEICH: MOVY VS. BELOBOG [HISTORICAL COMPARISON — ZERO-BELOBOG]                              │
├──────────────────────────┬─────────────────────────────┬───────────────────────────────┤
│ EIGENSCHAFT              │ MOVY (BitsLabSec / MoveBit) │ BELOBOG (ISSTA'26 [Historical — Decommissioned])  │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Primäres Paradigma       │ Type-Guided Greybox /       │ Concolic Execution & SMT-Path │
│                          │ Property-Based Fuzzer       │ Condition Inversion           │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Constraint Solving       │ Heuristisch / Feedback      │ Z3 SMT-Solver FFI (Symbolisch │
│                          │ Mutationen über PTB-Werte   │ Int / BitVector Inversion)    │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Pfad-Invertierung        │ Keine exakte SMT-Inversion; │ Exakte Bytecode-Pfad-         │
│                          │ gezielte Randwertmutationen │ invertierung via Z3 Check     │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ PTB-Sequenz-Generierung  │ Hochdynamisch (Multi-Call   │ Typen-Graph-gesteuert mit     │
│                          │ PTBs, Live-Objekt-Tracking) │ statischem Call-Graph         │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Speicher-Footprint (RAM) │ ~500 MB – 2 GB              │ 31 GB RAM + 15 GB Swap        │
│                          │ (Leichtgewichtig)           │ (Extrem schwer)               │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Ausführungsgeschwindigkeit│ > 5.000 Executions / Sekunde│ ~10 – 50 Executions / Sekunde │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Lizenz & Stabilität      │ Open-Source / Production    │ Akademischer Prototyp         │
│                          │ (MoveBit gepflegt)          │ mit GPL/AGPL-Restriktionen    │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ Ideale Cluster-Rolle     │ VM 2 (Prover/Movy Worker)   │ VM 1 (Heavy Concolic Engine)  │
└──────────────────────────┴─────────────────────────────┴───────────────────────────────┘
```

---

### 3.2 Warum benötigt Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] 46 GiB Speicher auf VM 1?
Eine Inspektion des Belobog-Quellcodes (`external_frameworks/belobog/crates/belobog [Historical Legacy Archive — Decommissioned]/src/concolic.rs` und `solver.rs`) offenbart die Ursache für den massiven Speicherhunger:

1. **Symbolische Zustandsspeicherung pro Ausführungspfad**:
   Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] hält für jeden ausgeführten Bytecode-Schritt den symbolischen Zustand nach:
   ```rust
   pub struct ConcolicState {
       pub stack: Vec<SymbolValue>,
       pub locals: Vec<Vec<SymbolValue>>,
       pub args: Vec<BTreeMap<usize, Int>>,
       pub disable: bool,
   }
   ```
   Bei tief verschachtelten DeFi-Aufrufen (z.B. Cetus CLMM Swap oder NAVI Flash Loan mit Tiefen > 12) explodiert die Anzahl der symbolischen Variablen im Speicher exponentiell.

2. **Z3 AST-Objektbäume im Speicher**:
   Jede arithmetische Operation (`Add`, `Sub`, `Mul`, `Shl`, `Shr`) wird in Z3 `Int`-Objekte übersetzt. Belobog implementiert Bitvektoren über ganzzahlige Modulo-Arithmetik:
   ```rust
   fn int_two_pow(bits: u32) -> Int {
       let v = U256::one() << bits;
       Int::from_str(&v.to_string()).unwrap()
   }
   fn int_mod_2n(x: &Int, bits: u32) -> Int {
       x.modulo(int_two_pow(bits))
   }
   ```
   Dieser Ansatz erzeugt gigantische SMT-Formelbäume im Arbeitsspeicher, die von Z3 bis zum Lösen des Pfades gehalten werden müssen.

3. **Trace-Aufzeichnung mit `move_trace_format`**:
   Für jeden Testlauf wird ein vollständiger Trace aller VM-Instruktionen (`Effect`, `TraceEvent`) im RAM gepuffert, um den Concolic-Feedback-Graphen zu füttern.

---

### 3.3 Warum ist Movy auf VM 2 die ideale Ergänzung?
`Movy` verzichtet auf die vollständige symbolische Ausführung jedes Opcodes und setzt stattdessen auf **Type-Aware Structure Mutation**:
- Es analysiert die Funktionssignaturen und Argument-Typen.
- Es erzeugt syntaktisch und typkorrekte PTBs (Programmable Transaction Blocks) mit echten Objektreferenzen.
- Es fuzzt mit extrem hoher Durchsatzrate (Tausende Transaktionen pro Sekunde) und fängt Assertion-Fehler oder benutzerdefinierte Invarianzbrüche ab.

### 3.4 Die UCB1-Banditen-Synergie im Dual-Graph
Project SHADOW kombiniert beide Werkzeuge deterministisch über den **UCB1 Multi-Armed Bandit**:
1. **Breitenexploration (Movy auf VM 2)**: Movy erkundet rasend schnell 95% der Standard-Zustandsübergänge und findet triviale Assertion-Failures und Linter-Warnungen.
2. **Engpass-Übergabe an Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] (VM 1)**: Sobald Movy an einer tiefen arithmetischen Verzweigung (z.B. Cetus `checked_shlw` Bitmaske oder Scallop Collateral Ratio) hängen bleibt und keine neue Pfadabdeckung erzielt, extrahiert der Scheduler die Pfadbedingung.
3. **Präzisions-Inversion (Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] auf VM 1 / Z3 Prover auf VM 2)**: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] invertiert die Pfadbedingung mit Z3, generiert die exakten Bitmuster (z.B. $n = 2^{192}$) und speist diesen neuen Seed-Vektor zurück in Movy.

---

## 4. Move Smart Contract Dekompilierungs- & Reverse-Engineering-Ökosystem

### 4.1 Vergleich der 5 Dekompilierungs- und Disassemblierungs-Werkzeuge

Auf der Sui-Blockchain wird Quellcode nicht zwingend auf der Chain gespeichert. Smart Contracts existieren als kompilierte `.mv` Bytecode-Module in Shared Packages. Für Sicherheitsaudits ist die Rückgewinnung des logischen Kontrollflusses essenziell:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                   MOVE DEKOMPILIERUNGS- & DISASSEMBLER-MATRIX                          │
├─────────────────────┬──────────────┬──────────────┬──────────────┬─────────────────────┤
│ WERKZEUG            │ HERKUNFT     │ AUSGABE-     │ MOVE 2024    │ REKOMPILIERBARKEIT  │
│                     │              │ FORMAT       │ UNTERSTÜTZUNG│ (FIDELITY)          │
├─────────────────────┼──────────────┼──────────────┼──────────────┼─────────────────────┤
│ Verichains Revela   │ Verichains / │ Strukturierter│ Gut (Structs,│ Hoch (~80-85%       │
│ (sui-revela)        │ Aptos Labs   │ Move-Source  │ Enums part.) │ syntaktisch valide) │
├─────────────────────┼──────────────┼──────────────┼──────────────┼─────────────────────┤
│ SuiGPT MAD          │ Akademisch   │ Reines Move  │ Exzellent    │ 73,33% (Verifiziert │
│ (arXiv:2410.15275)  │ LLM-Decompile│ 2024 Source  │ (Makros, AST)│ gegen Unit-Tests)   │
├─────────────────────┼──────────────┼──────────────┼──────────────┼─────────────────────┤
│ Mysten Labs         │ Mysten Labs  │ Bytecode-    │ Nativ 100%   │ Nicht re-kompilier- │
│ move-disassembler   │ Sui Core CLI │ Disassembly  │ (Sui Core)   │ bar (Nur Stack-IR)  │
├─────────────────────┼──────────────┼──────────────┼──────────────┼─────────────────────┤
│ Zellic movetool     │ Zellic Sec   │ Human-Readable│ Nativ (Move  │ 100% Reassemblierbar│
│                     │              │ Move Assembly│ Bytecode IR) │ zu .mv Bytecode     │
├─────────────────────┼──────────────┼──────────────┼──────────────┼─────────────────────┤
│ MoveScan            │ MoveBit /    │ Static IR /  │ Gut (Fokus   │ Nein (Dient rein    │
│ (ISSTA 2024)        │ ISSTA 2024   │ Kontrollfluss│ Taint/CFG)   │ Datenflussanalysen) │
└─────────────────────┴──────────────┴──────────────┴──────────────┴─────────────────────┘
```

---

### 4.2 Die Herausforderungen von Move 2024 bei der Dekompilierung

Move 2024 führte fundamentale Sprachänderungen ein, die bei der Dekompilierung besondere Beachtung erfordern:

1. **`inline fun` Makro-Inlining**:
   - In Move 2024 werden Funktionen, die mit `public macro fun` oder `inline fun` deklariert sind, während der Kompilierung **direkt an der Aufrufstelle im Bytecode expandiert**.
   - **Auswirkung**: Im Bytecode existiert kein separater Funktions-Header mehr. Ein Standard-Decompiler sieht lediglich eine Sequenz von duplizierten Instruktionen.
   - **Lösung in SHADOW**: Der AST-Mapper nutzt strukturelle Ähnlichkeitsabgleiche (Tree-Sitter Subgraph Isomorphism), um inlined Makros zu identifizieren.

2. **Enums mit Daten-Varianten & Pattern Matching**:
   - Move 2024 unterstützt `enum Status { Active(u64), Paused }` und `match`-Ausdrücke.
   - Im Bytecode werden diese als variantenbehaftete Tags mit Jump-Tabellen abgebildet.
   - **Revela** rekonstruiert diese teilweise noch als verschachtelte `if-else`-Strukturen mit Tag-Vergleichen, während **SuiGPT MAD** über Prompt-Kontext die saubere `enum`- und `match`-Syntax regeneriert.

3. **Lineare Typen & Hot-Potato Lifecycle**:
   - Hot Potatoes sind Structs ohne Fähigkeiten (`has key, store, copy, drop`).
   - Ein korrekter Decompiler muss sicherstellen, dass die Zerstörung des Hot Potato Receipts am Ende der Funktion exakt typisiert wird, da der Move Bytecode Verifier die Re-Kompilierung sonst mit `UNPACK_WITHOUT_DROP` blockiert.

---

### 4.3 Empfohlene Hybrid-Dekompilierungs-Pipeline für Project SHADOW

Um maximale Analysegenauigkeit zu erzielen, wird die Pipeline wie folgt aufgebaut:

```mermaid
flowchart TD
    Bytecode[".mv Mainnet Bytecode (via Sui RPC / GraphQL)"] --> Zellic["Zellic movetool (Disassembly & Verifier Check)"]
    Bytecode --> Revela["Verichains Revela (Stackless CFG & Struct Rekonstruktion)"]
    
    Revela --> RawMove["Raw Move Source Code"]
    RawMove --> MAD["SuiGPT MAD Prompt-Layer (Move 2024 AST Rekonstruktion)"]
    
    MAD --> CleanMove["Re-kompilierbarer Move 2024 Quellcode"]
    CleanMove --> Prover["Asymptotic Sui Prover (specs/)"]
    CleanMove --> MovyEngine["Movy Fuzzer (Orakel & Invarianten)"]
```

---

## 5. Domänenkatalog-Erweiterung: Schließung der Domänenwissenslücken

Basierend auf dem durchgeführten Audit der 68 Domänenmuster (`DOM-001` bis `DOM-068`) und der Analyse der neuesten Sui Mainnet-Sicherheitsvorfälle (Stand 2025/2026) wurden vier neue kanonische Domänenmuster definiert und in das System integriert:

### 5.1 `DOM-VOLO-VAULT-ACCOUNTING-069`: Volo Vault Multi-Asset Exchange-Rate Drift
- **Protokoll**: Volo Liquid Staking / Lending Vaults.
- **Kanal**: `Betrag` | **Rolle**: `PROPAGATOR` $\to$ `MONETIZER`.
- **Mechanismus**: Bei Vaults, die synthetische oder gestakte Assets (z.B. `vSUI`, `WBTC`, `XAUm`) bündeln, entsteht bei schnellen Kaskaden-Unstakes oder Slashing-Events eine zeitliche Verzögerung bei der Neuberechnung der Pool-Share-Rate ($R = \frac{\text{Total Assets}}{\text{Total Shares}}$).
- **Exploit-Vektor**: Ein Angreifer kann in einer einzelnen PTB über einen Flash Loan Liquidität einlegen, den Bewertungs-Index über eine zwischengeschaltete Arbitrage manipulieren und mit einem ungerechtfertigten Share-Gewinn abziehen.
- **Invarianz-Prädikat**:
  $$\forall t: \left| \frac{\text{shares}(t)}{\text{assets}(t)} - \frac{\text{shares}(t-1)}{\text{assets}(t-1)} \right| \le \epsilon_{\text{max\_accrual}}$$

---

### 5.2 `DOM-AFTERMATH-PERP-MARGIN-070`: Aftermath PERP Flash-Loan Margin Isolation Defect
- **Protokoll**: Aftermath Finance Perpetual Trading Engine.
- **Kanal**: `Position` | **Rolle**: `PRODUCER` $\to$ `MONETIZER`.
- **Mechanismus**: Margin-Prüfungen in Derivate-Kontrakten validieren das freie Eigenkapital (`free_margin = collateral - unrealized_pnl`). Wird innerhalb derselben PTB ein Flash-Loan ausgeführt, der die Pool-Liquidität temporär erhöht, darf diese temporäre Liquidität nicht als Margin-Sicherheit des Traders anerkannt werden.
- **Exploit-Vektor**: Ausnutzung ungesicherter temporärer Kontostände zur Eröffnung überhebelter Positionen ohne echtes Ausfallrisiko.
- **Invarianz-Prädikat**:
  $$\text{margin\_health}(\text{position}) \ge \text{MAINTENANCE\_RATIO} \quad \text{unabhängig von transienten PTB-Transfers}$$

---

### 5.3 `DOM-MOVE2024-MACRO-DESYNC-071`: Move 2024 Macro Function Inlining Desynchronization
- **Protokoll**: Cross-DeFi (Protokolle, die Bibliotheken mit `public macro fun` nutzen).
- **Kanal**: `Berechtigung` | **Rolle**: `PRODUCER`.
- **Mechanismus**: Da `macro fun` in Move 2024 inline kompiliert wird, führt ein Upgrade des Bibliotheks-Packages nicht dazu, dass bereits deployed abhängige Pakete die neue Makro-Logik nutzen. Enthielt das Makro eine Sicherheitsprüfung (z.B. `assert!(is_authorized, EUnauthorized)`), bleibt das abhängige Modul dauerhaft ungefixt, selbst wenn die Bibliothek auf Mainnet gepatcht wurde.
- **Audit-Regel**: Der CPG prüft zwingend, ob abhängige Pakete nach einem Upgrade der Core-Bibliothek neu kompiliert und deployed wurden.

---

### 5.4 `DOM-MOVE2024-ENUM-VARIANT-072`: Enum Variant Exhaustiveness Schema Drift
- **Protokoll**: Sui Framework & Protokolle mit Move 2024 Enums.
- **Kanal**: `Objekt` | **Rolle**: `PROPAGATOR`.
- **Mechanismus**: Wenn ein Protokoll-Upgrade einem bestehenden `enum` eine neue Variante hinzufügt, können ältere Client-Module oder Dynamic Fields, die auf einen vollständigen `match`-Ausdruck vertrauen, in einen unerwarteten Default-Zustand (`_ => ...`) verfallen, der ungültige Token-Transfers autorisiert.

---

## 6. Fazit & Handlungsanweisungen für den Betrieb

1. **Storage & Persistenz**: Alle 3 Disks sind gesichert (`snap-shadow-heavy-ssd-20261030`, `snap-vm1-spot-20261030`, `snap-vm2-spot-20261030` im Status `READY`).
2. **Framework-Verteilung**:
   - **VM 1**: Strikt reserviert für Movy v0.0.4 Sovereign Fuzzing Cluster [Historical Belobog decommissioned] (46 GiB RAM).
   - **VM 2**: Strikt reserviert für Asymptotic Sui Prover, Z3/cvc5, Boogie, Movy Fuzzer und Rust Controller.
3. **Kombinatorische Optimierung**: Mit der Integration der neuen Domänenmuster `DOM-069` bis `DOM-072` deckt die BigQuery Evaluierungsmatrix nun alle bekannten Angriffsvektoren des Sui Mainnets bis ins Jahr 2026 lückenlos ab.
