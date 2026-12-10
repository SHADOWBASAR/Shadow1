# Kapitel 42: Dual-GCP Frankfurt Topologie, 10-Worker Movy & SSOT-Vollaktivierung (`PKG-105..114`, `v22.1`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** `docs/plans/sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`  
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP41`](CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md) &bull; [`STAGE-21`](../stages/STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md) &bull; [`implementation_plan.md` (`Kapitel 43`)](../../../implementation_plan.md)

---

### § 42.1 Dual-GCP Frankfurt Cluster (< 1ms Inter-VM Latenz)
1. **GCP Node 1 (`shadow-spot-control` / `34.179.193.198` / `europe-west3-a`):**
   - Hardware: `n2-custom-12-114688-ext` (12 vCPU / 112 GiB RAM), `/dev/shm = 32 GiB`, Ubuntu 24.04.5 LTS.
   - Fuzzing Core: 10 Movy v0.0.4 Worker bei `nice 5` (Drop-In `zzzz-v22-10w-nice5-online.conf`), CPU Load ~9–11 (2 Cores Headroom).
   - Online-Hydrierung: Öffentliche Sui Mainnet gRPC/GraphQL Endpunkte (`https://fullnode.mainnet.sui.io` + `https://graphql.mainnet.sui.io/graphql`) hydrieren echtes State-RAM `env.bin` im 83 GiB freien Speicher.
   - Ports: `:9002` (dedizierter unpatched PARALLAX RocksDB Fork CP `341905794`), `:9005` **FREI** (vom Fuzzing entkoppelt), Prometheus `:9101`.
2. **GCP Node 2 (`instance-20261210-151437` / `35.234.72.132` / `europe-west3-b`):**
   - Hardware: `c2d-highmem-8` (8 vCPU / 64 GiB RAM), Ubuntu 24.04.5 LTS (< 1ms Inter-VM VPC Latenz zu Node 1).
   - Heavy Formal Verifier: Asymptotic `sui-prover 1.5.3`, `boogie 3.5.8`, `cvc5 1.4.2`, `z3 4.15.3`, `revela 1.0.0`, `skry` (mit `-r rules` Wrapper), `knowdit`.
   - Graph & BQ-Ersatz: Kùzu CPG AST Engine (78.569 AstNodes, 19.063 CpgNodes), Neo4j 5.26 (`:7474/:7687`), DuckPGQ (114/114 Offline BQ Views, 74.652 Zeilen).
   - Port `:9006`: Isolierter Patched-Control Fork (`D_patched != D_unpatched`).
3. **Archivierte Azure-Topologie (`40.90.237.97`):**
   - Vollständig deallokiert; alle Datenbanken, Korpora und Dienste verlustfrei nach Frankfurt migriert.
4. **Edge & Local Nodes:**
   - Jetson Orin Nano (`or@192.168.178.36`): 8-Op GPU Sparse-Leontief (`CUDA 13.2`, `MRR=0.9870`, 29k CPG-Knoten, asynchrone SHA-256 Receipts über Laptop-Brücke).
   - LAN Heavy PC (`ff@192.168.178.41`): Entkoppelter LAN Prover / Witness Worker.

---

### § 42.2 Topologie- & Datenfluss-Architektur

```mermaid
flowchart TD
    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.193.198)"]
        N1_MOVY["10x Movy v0.0.4 Workers (nice 5)"]
        N1_HYDR["Online Sui Mainnet Hydration (env.bin 83 GiB RAM)"]
        N1_9002["PARALLAX Unpatched Fork (:9002, CP 341905794)"]
        N1_9005["Port :9005 FREI (entkoppelt)"]
        N1_CTRL["rust_controller (:9090)"]
        N1_PROM["Prometheus Exporter (:9101)"]
        N1_HYDR --> N1_MOVY
        N1_CTRL --> N1_MOVY
        N1_CTRL --> N1_9002
        N1_CTRL --> N1_PROM
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132)"]
        N2_PROV["sui-prover + Boogie + Z3 + cvc5"]
        N2_GRAPH["Neo4j 5.26 (:7687) + DuckPGQ"]
        N2_CPG["Kùzu CPG AST Engine (78k AstNodes)"]
        N2_9006["PARALLAX Patched Fork (:9006)"]
    end

    subgraph EDGE_LAYER["Edge & Local Workstations"]
        JETSON["Jetson Orin (CUDA 13.2 29k Leontief)"]
        PC["LAN Heavy Prover Worker"]
    end

    NODE1 <-->|Frankfurt Inter-VM Tunnel latency lt 1ms| NODE2
    N2_9006 -.->|Patched Control Check| N1_CTRL
    N2_CPG -.->|CPG Facts and Arrow Projection| N1_CTRL
    N2_GRAPH -.->|DualGraph Sync| N1_CTRL
    EDGE_LAYER -.->|Async Laptop Bridge| NODE1
    EDGE_LAYER -.->|Async Laptop Bridge| NODE2
```

---

### § 42.3 SSOT-Regeln & Schutzgesetze
- **`F-27` / `F-28`:** 28 gebundene lokale Crates (`bound_local_crates_count() == 28`), `pub mod monitor;` und Graphen/Stores unberührt erhalten (`0` DB-Resets).
- **Evidenzschranke (`E1 != E2 != E3`):**
  - `E1`: Hinweise / Heuristiken / statische Vorfilter (aktiv).
  - `E2`: Technische Verifikation über `>= 2` orthogonale Familien + deterministische Patched Control (`D_unpatched != D_patched`). Aktueller Stand: **`E2 = 0`**.
  - `E3`: Reale ökonomische Ausbeutbarkeit `> $100` auf Mainnet-Checkpoint + Patched Control `<= $0` + Reviewer-Signoff. Aktueller Stand: **`E3 = 0`**, **`full_loop_accepted = false`**.
- **1-Writer-Disziplin:** Disjunkte Claims für alle Spezialisten; alle geänderten JSON-Dateien müssen `python -m json.tool` fehlerfrei passieren.
