# 04: STORAGE, DATABASES & THE 5 MEMORY LAYERS

**Project SHADOW — Vollständige Spezifikation der 5 Speicherschichten**  
**Stand:** 05.11.2026

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument beschreibt die 5 hierarchischen Speicherschichten von Project SHADOW: Layer 1 (`/dev/shm/shadow_ipc`), Layer 2 (Kùzu Embedded L2 CPG, 1,08 GB), Layer 3 (Neo4j Master L3 `:7687`), Layer 4 (Knowdit SQLite & Sophia III `asi_arch_memory.db`) und Layer 5 (BigQuery AI & Cloud Spanner).
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **Übersicht der 5 hierarchischen Speicherschichten** (Zeilen 32–45)
> - **Layer 1: `/dev/shm/shadow_ipc` (Zero-Copy Shared Memory)** (Zeilen 46–59)
> - **Layer 2: Kùzu Embedded L2 (`data/memory/kuzu_db`)** (Zeilen 60–83)
> - **Layer 3: Neo4j Master L3 (`bolt://127.0.0.1:7687`)** (Zeilen 84–100)
> - **Layer 4: Knowdit SQLite & Sophia III Episodic Memory** (Zeilen 101–102)
>   - **1. Knowdit Unified Graph (`shadow_unified_graph.sqlite3`)** (Zeilen 103–110)
>   - **2. Sophia III Episodic Memory (`asi_arch_memory.db`)** (Zeilen 111–126)
> - **Layer 5: BigQuery & Cloud Spanner (Makro-Ebene)** (Zeilen 127–128)
>   - **1. Google Cloud BigQuery (`shadow-9cd16-513712.shadow_asi_arch`)** (Zeilen 129–137)
>   - **2. Google Cloud Spanner (`shadow1.shadow_unified_graph`)** (Zeilen 138–145)

---

## Übersicht der 5 hierarchischen Speicherschichten

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [Layer 1] Zero-Copy IPC (/dev/shm/shadow_ipc)         ──► Latenz: < 1 µs               │
│ [Layer 2] Kùzu Embedded CPG (data/memory/kuzu_db)     ──► Latenz: < 15 µs (1,08 GB)    │
│ [Layer 3] Neo4j Master L3 (bolt://127.0.0.1:7687)      ──► Latenz: < 2 ms (13,4 GB RSS) │
│ [Layer 4] Knowdit SQLite & Sophia III Episodic Memory ──► Transaktional (542 Findings) │
│ [Layer 5] BigQuery (shadow_asi_arch) & Cloud Spanner  ──► Makro-Speicher (373.740 Raum)│
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Layer 1: `/dev/shm/shadow_ipc` (Zero-Copy Shared Memory)

- **Speicherort:** `/dev/shm/shadow_ipc/` (Mount auf `tmpfs`, 32 GB RAM-Disk).
- **Status:** **38 aktive Dateien (193 KB)**, latenzfreie In-Memory Kommunikation zwischen Belobog und Movy.
- **Kern-Dateien:**
  - `movy_belobog_bridge_seeds.json`: Synchronisierte Seeds und Objectives beider Fuzzer.
  - `movy_seed_witness_0.json` bis `movy_seed_witness_29.json`: Vom SMT-Racer (`cvc5`/`Z3`) berechnete 256-Bit `SAT`-Belegungen, die direkt in die Fuzzer-Queues injiziert werden.
  - `solver_witnesses.json`: Konsolidierte Liste aller SAT-Modelle.
  - `macro_math_and_796_matrix.json`: Die **796 validen Multi-Protokoll-Triplets**.
  - `telemetry_summary.json`: Real-Time Hardware- und Fuzzer-Metriken.
  - `kuzu_l2_summary.json`: Schnappschuss der CPG-Kanten.

---

## Layer 2: Kùzu Embedded L2 (`data/memory/kuzu_db`)

- **Speicherort:** `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db`
- **Dateigröße:** **1.077.760 KB (~ 1,08 GB)**
- **Latenz:** **`< 15 µs`** (im Hot-Path des Fuzzers direkt per C-API/Python eingebunden).
- **Knoten- & Kantenzahlen:**
  - `MovyModuleNode`: 111 Knoten
  - `MovyFunctionNode`: 769 Knoten
  - `MissionTripletNode`: **796 Knoten** (alle validen Multi-Protokoll-Triplets)
  - `MovyCallsEdge`: 1.764 Kanten
- **Die 8 strukturellen CPG-Kantentypen in Kùzu:**
  1. `reads_feed`: Funktion liest Preis/Orakel-Zustand.
  2. `guards`: Funktion schützt Zustandsübergang mit `assert!`.
  3. `writes_shared`: Funktion modifiziert ein globales `SharedObject`.
  4. `upgraded_from`: Paket-Upgrade-Kante ($V_1 \to V_2$).
  5. `pinned_to`: Gebunden an ein spezifisches Protokoll.
  6. `takes_cap`: Erfordert eine Authentifizierungs-Capability (`AdminCap`, `TradeCap`).
  7. `checks_sender`: Prüft `tx_context::sender(ctx)`.
  8. `wraps_object`: Kapselt ein inneres Objekt via Dynamic Field / DOF.
- **Die W1–W10 Prädikatspfade:**
  Steuern die Mutationsgewichte direkt in Movy (`L5`) und Belobog (`sequence.rs`).

---

## Layer 3: Neo4j Master L3 (`bolt://127.0.0.1:7687`)

- **Dienst:** Neo4j Community Server 5.26+
- **Port:** `7687` (Bolt) und `7474` (HTTP)
- **Speicher-Footprint:** **`13,4 GB RSS`** im Hauptspeicher der Master-VM (PID 2280356).
- **Topologie:** **`6.402 Knoten`** und **`9.512 Kanten`**.
- **Zugangsdaten:**
  - URI: `bolt://127.0.0.1:7687`
  - Benutzer: `neo4j`
  - Passwort: `shadow_asi_2026`
- **Mathematische Funktion:**
  Berechnet die globale **Leontief-Kontagionsmatrix**:
  $$\mathbf{L} = (\mathbf{I} - \mathbf{A})^{-1}$$
  um systemische Kaskaden-Risiken über Lending-Pools, Liquidations-Pfade und Oracle-Abhängigkeiten global zu modellieren.

---

## Layer 4: Knowdit SQLite & Sophia III Episodic Memory

### 1. Knowdit Unified Graph (`shadow_unified_graph.sqlite3`)
- **Pfad:** `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` (964 KB)
- **Tabellen & Zähler:**
  - `contract`: 179 Verträge
  - `function`: 1.824 Funktionen
  - `function_call`: 3.253 Aufrufbeziehungen
  - `move_struct`: 308 Move-Structs

### 2. Sophia III Episodic Memory (`asi_arch_memory.db`)
- **Pfad:** `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db`
- **Tabellen & Zähler:**
  - `sophia_episodes`: 17 Episoden
  - `graph_nodes`: 168
  - `graph_edges`: 100
  - `domain_patterns`: 68
  - `propertyspec_templates`: 20
  - `calibration_pairs`: 16
  - `multi_defect_combinations`: 485
  - `cognee_fp_penalties`: 14
  - `verified_findings_v4`: **542 verifizierte Funde**
- **Funktion:** Adaptive Mutationssteuerung via Discounted UCB ($\gamma = 0{,}95$) und MAP-Elites-Archivierung (200 Zellen).

---

## Layer 5: BigQuery & Cloud Spanner (Makro-Ebene)

### 1. Google Cloud BigQuery (`shadow-9cd16-513712.shadow_asi_arch`)
- **89 Tabellen**
- **Kern-Tabellen:**
  - `function_defect_eval_space`: **373.740 Zeilen** ($12.458 \text{ Funktionen} \times 30 \text{ Defektklassen}$).
  - `combinatorics_multi_defect_matrix`: **796 Zeilen** (Die gefilterten Triplets).
  - `autonomous_bqai_discovery_findings`: **405.312 Zeilen** historische Erkennungen.
  - `verified_findings_v4_catalog`: **1.863 Zeilen**.
  - `verified_bounties`: **63 Zeilen**.

### 2. Google Cloud Spanner (`shadow1.shadow_unified_graph`)
- **Schema:** ISO-GQL Property Graph
  - `GraphNodes` (1.670 Knoten)
  - `GraphEdges` (1.999 Kanten)
  - `FrameworkExecutions` (Echtzeit-Tracking)
  - `VerifiedFindings` (542 persistierte Einträge)
- **Funktion:** Transaktionaler Inter-Framework-Bus zwischen Cloud und Master-VM.

