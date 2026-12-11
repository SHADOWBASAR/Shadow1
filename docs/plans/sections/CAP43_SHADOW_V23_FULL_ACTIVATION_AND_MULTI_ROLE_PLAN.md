# Kapitel 43: SHADOW v23.0 Multi-Role Movy, Node 2 Vollast & Framework-Aktivierung (`PKG-115..124`, `v23.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** `docs/plans/sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md`  
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP42`](CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md) &bull; [`STAGE-22`](../stages/STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md) &bull; [`implementation_plan.md` (`Kapitel 44`)](../../../implementation_plan.md) &bull; [`00-MASTER-ARCHITECTURE-PLAN.md` (`§49.24`)](../../00-MASTER-ARCHITECTURE-PLAN.md)

---

### § 43.1 Die fünf Kern-Achsen von SHADOW v23.0

1. **Multi-Role Movy v0.0.4 Aufteilung (Track T2, `@flash-fw-deps-check`):**
   - **6x Fuzzing-Worker (`--flash-wrapper`):** Fokussiert auf dynamische Flash-Loan- und Reentrancy-Sequenzen (`cetus`, `scallop`, `navi`, `suilend`).
   - **2x TreeTracer-Worker (`--tree-tracer`):** Tiefen-Pfadexploration und Call-Tree-Verzweigungsanalyse gegen komplexe Multi-Hop-Router.
   - **1x Static-Analysis-Worker (`--static-analysis`):** Move-Bytecode Invarianten- und Capability-Leck-Prüfung.
   - **1x Trace-Tx-Worker (`--trace-tx`):** Deterministische Replay-Trajektorien aus echten Mainnet-Checkpoints.
   - **CLI-Flags & Forks:** Echte Pyth 149B BCS-Objekte und gRPC Forks (:9002 unpatched, :9006 patched auf Node 2) werden über native CLI-Parameter eingebunden; kein Blindlauf gegen statische 9MB Stubs.

2. **Dedizierter Online-Hydrator im RAM (Track T2, `@flash-fw-deps-check`):**
   - Kontinuierlicher Streaming-Hydrator (`sui_online_state_hydrator.py`), der aktuelle On-Chain-Zustände via Sui Mainnet gRPC/GraphQL direkt in das 83 GiB freie RAM (`/dev/shm/shadow_ipc/env.bin`) streamt.
   - Beseitigt veraltete Test-Snapshots; garantiert stets frische Account-, Pool- und Oracle-Daten für alle 17 Kernprotokolle.

3. **Vollast & Aufgaben-Auslagerung auf Node 2 (Track T2 & T3, `@flash-fw-deps-check` & `@graph-leiter`):**
   - Auslagerung der rechenintensiven Datalog- und Graph-Scanner (`skry` mit Py3.12-Fix und `knowdit` Rex/ItyFuzz) von Node 1 auf die 8-vCPU Heavy VM Node 2 (`instance-20261210-151437` / `35.234.72.132`).
   - SMT-Queue-Drainer routet schwere Z3/cvc5-Verifikationsanfragen über den Inter-VM-Tunnel (< 1ms) an Node 2.
   - 17-Protokoll CPG-Population auf Node 2: Kùzu CPG AST Engine generiert vollständige Repräsentationen für alle 17 Protokolle ohne RAM-Konkurrenz auf Node 1.

4. **Rust Controller Härtung & E2_TECHNICAL Entkopplung (Track T1, `@rust-leiter`):**
   - **Beseitigung aller 127 `>$100`-Schranken:** Rein technische Invariantenbrüche, Reentrancy, Hot Potato Receipt Substitution und Capability Leaks qualifizieren sich unmittelbar für `E2_TECHNICAL` (Bayes $\ge 0.9346$, 2 Zeugenfamilien + Patched Negative Control), ohne willkürliche Finanzschranken.
   - **ValidationGate 8-Rule Phi-Filter:** Direkter Live-Call im Controller-Hot-Path filtert False Positives deterministisch heraus.
   - **PUMA & Graphnosis IPC-Konsum:** Aufnahme der exportierten Wissensgraphen-Vektoren aus `/dev/shm` in die UCB1-Bandit-Schleife.
   - **Gate-A DOF Snapshot:** Atomare Erfassung der Freiheitsgrade zur Laufzeit-Konsistenzprüfung.

5. **Multi-Graph Konsolidierung & Math Feedback (Track T3 & T4, `@graph-leiter` & `@math-leiter`):**
   - **Kùzu L2 Arrow Clobbering-Schutz:** Transaktionales Atomic-Rename und Versionierung für alle Arrow-IPC-Dateien.
   - **Neo4j 03N90 Cartesian Fix:** Eliminierung kartesischer Produktabfragen im Dual-Graph-Writeback; saubere Beziehungspflege über :7687.
   - **QualityAtlas & EvidenceCube Live-Feedback:** 30 kanonische Defektklassen und 8 Cyber-Quellen werden ohne Lookahead in die Leontief-Matrizen zurückgekoppelt.

---

### § 43.2 Multi-Role Dual-GCP Topologie-Diagramm (Movy, gRPC, Hermes & 17 Protokolle)

```mermaid
flowchart TD
    subgraph SUI_FEEDS["Sui Mainnet & Public Feeds"]
        HERMES["Pyth Hermes Oracle Service (VAA Feeds & 149B BCS PriceInfo)"]
        MAINNET_RPC["Sui Mainnet gRPC / GraphQL (Live Account & Dynamic Fields)"]
    end

    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.193.198, 12 vCPU / 112 GiB)"]
        HYDR["Online RAM Hydrator (sui_online_state_hydrator.py)"]
        SHM["/dev/shm/shadow_ipc (32 GiB RAM, env.bin, Arrow IPC, SAT Witnesses)"]
        F_9002["PARALLAX Unpatched Fork (:9002 gRPC)"]
        CTRL["rust_controller (:9090 IPC, :9101 Prom, 0 Schranken, Phi-Filter, UCB1)"]
        
        subgraph MOVY_CLUSTER["Movy v0.0.4 Multi-Role Cluster (10 Worker, nice 5)"]
            M_FUZZ["6x Fuzzing Worker (--flash-wrapper cetus/scallop/navi/suilend/deepbook)"]
            M_TREE["2x TreeTracer Concolic Worker (run_tx_trace Opcode Exploration)"]
            M_STAT["1x Static Analysis Worker (Bytecode Invarianten & ACL Scanner)"]
            M_TX["1x Trace-Tx Worker (Deterministische Checkpoint-Trajektorien)"]
        end

        HYDR -->|Live Stream| SHM
        SHM -->|Objects, Onchains, Histories| MOVY_CLUSTER
        F_9002 -->|State Fork :9002| MOVY_CLUSTER
        CTRL -->|Dispatch & UCB1 Arm Selection| MOVY_CLUSTER
        CTRL -->|PTB Replay Validation| F_9002
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132, 8 vCPU / 64 GiB)"]
        N2_9006["PARALLAX Patched Fork (:9006 gRPC Control)"]
        N2_SKRY["Skry Datalog (Py3.12) & Knowdit Rex/ItyFuzz Engine"]
        N2_SMT["Z3 + cvc5 SMT Racer & Prover Queue"]
        N2_KUZU["Kùzu CPG AST Engine (17 Protokolle, L2 Arrow Clobbering Guard)"]
        N2_NEO4J["Neo4j 5.26 Master (Cartesian Fix, :7687 Bolt, :7474 HTTP)"]
    end

    subgraph EDGE_LAN["Edge & LAN Subsysteme"]
        JETSON["Jetson Orin (192.168.178.36, 8-Op Leontief GPU, CUDA 13.2)"]
        PC["LAN Heavy Prover Worker (192.168.178.41, Offline/Witness)"]
    end

    MAINNET_RPC -->|Continuous Hydration| HYDR
    HERMES -->|--pyth-vaa-prefix Injection| MOVY_CLUSTER
    
    NODE1 <-->|Frankfurt Inter-VM VPC Tunnel lt 1ms| NODE2
    N2_9006 -.->|Patched Control Check D_unpatched != D_patched| CTRL
    N2_KUZU -.->|PUMA / Graphnosis Arrow Streaming| SHM
    N2_SMT -.->|SAT Witnesses & SMT Drains| SHM
    N2_SKRY -.->|Datalog Fact Ingestion| N2_KUZU
    N2_KUZU <-->|Dual-Graph Sync :7687| N2_NEO4J
    
    JETSON -.->|Async Prior Push leontief_atlas_priors.sbf| CTRL
    PC -.->|Witness Generation| CTRL
```

---

### § 43.3 Disziplin & Schutzgesetze

- **F-27 / F-28 Invarianten:** Unveränderter Erhalt aller 28 gebundenen lokalen Crates (`bound_local_crates_count() == 28`), `pub mod monitor;` und 0 DB-Resets.
- **Evidenz-Disziplin:** Strikte Trennung von `E1` (Hinweis/Kandidat) vs. `E2_TECHNICAL` (2 Zeugen + Patched Negative Control `D_unpatched != D_patched`) vs. `E3_ECONOMIC` (Mainnet PARALLAX Replay `> $100` + Zero-Loss Control).
- **1-Writer-Claim:** Disjunkte Grenzen zwischen den Fachleitern strikt gewahrt; keine parallelen Schreibzugriffe auf denselben Dateien.
