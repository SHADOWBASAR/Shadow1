# STAGE-22: SHADOW v23.0 Multi-Role Movy, Node 2 Vollast & Framework-Aktivierung (`PKG-115..124`, `v23.0`)

> **Stufen-Verantwortlicher:** `@coordinator` / `@rust-leiter` / `@azure-deploy-sync` / Abteilungs-Leiter  
> **Kanonisches Master-Kapitel:** [`CAP43`](../sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md)  
> **Zuständige Pakete:** `PKG-115` bis `PKG-124`  
> **Stand:** 2026-12-11, `v23.0` / `PKG-115+`

---

## Kanonische Stufen- & Versions-Zuordnung (`v23.0`)

| Produktversion | Stage | CAP | Kapitel | Paket | Commit | Beleg |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `v23.0` | **Stufe 22** ([`STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md`](STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md)) | [`CAP43`](../sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md) | Kapitel 43 (und Kapitel 44) | `PKG-115..124` | `c34dd2a8` | [`docs/progress.json#/pkg115_124_v23_full_activation_2026_12_11`](../../progress.json) |

---

## 1. Auftrag & Zielsetzung
Vollständige Aktivierung aller Frameworks ohne Movy-Blindlauf gegen veraltete 9MB `env.bin`-Snapshots; saubere Multi-Role-Movy-Aufteilung (6x Fuzzing, 2x TreeTracer, 1x Static Analysis, 1x Trace-Tx) mit echten Pyth 149B BCS-Objekten und gRPC-Forks; kontinuierliche Online-RAM-Hydrierung; Entlastung von Node 1 durch Auslagerung von Skry Datalog, Knowdit und der SMT-Queue auf Node 2 (`instance-20261210-151437`); Beseitigung aller 127 `>$100`-Schranken im Rust Controller für rein technische `E2_TECHNICAL`-Qualifikation; Konsolidierung der Kùzu L2 Arrow-Pipeline und Neo4j-Abfragen; sowie Schließen der Feedback-Schleife mit QualityAtlas und EvidenceCube.

---

## 2. Abnahme-Kriterien nach Tracks (Definition of Done)

1. **Track T1 (Rust Controller Härtung — `@rust-leiter`): [COMPLETED in #149]**
   - Vollständige Bereinigung aller 127 willkürlichen `>$100`-Finanzschranken für rein technische `E2_TECHNICAL`-Qualifikation.
   - ValidationGate 8-Rule Phi-Filter Live-Call im Controller-Hot-Path aktiv (`main.rs:5248-5295`).
   - PUMA & Graphnosis IPC-Konsum aus `/dev/shm` in die UCB1-Bandit-Schleife integriert (`invariant_synthesizer.rs:2313-2316`).
   - Gate-A DOF Snapshot zur Laufzeitüberwachung implementiert und verifiziert (`main.rs:9704-9770`).
   - Alle 28 Crates kompilieren fehlerfrei (`bound_local_crates_count() == 28`), `pub mod monitor;` intakt, tests 33/33 PASS.

2. **Track T2 (Multi-Role Movy & Node 2 Auslagerung — `@flash-fw-deps-check`): [COMPLETED in #150]**
   - Movy 10-Worker Multi-Role Aufteilung aktiv: 6x Fuzzing (`--flash-wrapper`), 2x TreeTracer (`--tree-tracer`), 1x Static Analysis (`--static-analysis`), 1x Trace-Tx (`--trace-tx`).
   - Dedizierter Online-Hydrator im RAM für tiefe und frische `env.bin` aktiv; Pyth `--pyth-vaa-prefix` 4-Schritt PTB Hydration aktiv.
   - Skry Datalog (Py3.12-kompatibel) und Knowdit Rex/ItyFuzz auf Node 2 ausgelagert.
   - SMT-Queue wird über Inter-VM-Tunnel an Z3/cvc5 auf Node 2 geleitet. Tests 19/19 PASS (`test_v21_movy_hydration_and_parallax_ports.py`).

3. **Track T3 (Graph-Infrastruktur & Node 2 CPG — `@graph-leiter`): [COMPLETED in #148]**
   - 17-Protokoll Kùzu CPG-Population auf Node 2 erfolgreich abgeschlossen.
   - Kùzu L2 Arrow Clobbering-Schutz mit atomarem Rename (`.tmp` + `os.replace`) und Versionierung in `sync_unified_multi_graph.py` implementiert (79.475 Zeilen geschützt).
   - Neo4j 03N90 Cartesian Fix implementiert (keine kartesischen Produkt-Queries über :7687, Indizes angelegt).
   - PUMA Rules R01..R10 & Graphnosis Wissensexport nach `/dev/shm` fehlerfrei aktiv.
   - Test-Parität: `test_v23_kuzu_l2_protection_and_puma_export.py` (4/4 PASS), `test_neo4j_cognee_puma_graphnosis.py` (10/10 PASS).

4. **Track T4 (Math, QualityAtlas & Defekttaxonomie — `@math-leiter`): [COMPLETED]**
   - QualityAtlas & EvidenceCube Live-Feedback aktiv geschaltet (`research/quality_atlas/`, `nonlinear_graph_engine.py`).
   - Vollständiges Mapping der 30 kanonischen Defektklassen und 8 Cyber-Quellen.
   - Keine Lookahead-Verzerrung in den Leontief-Gewichtsmatrizen; tests 19/19 PASS (`test_v21_antifp_leontief_atlas_e2_tech.py`).

5. **Track T5 (SSOT, Dokumentation & Gate A–D Verifikation — `@azure-deploy-sync` & `@egm-verifier`): [COMPLETED in #145/#146]**
   - `CAP43` und `STAGE-22` angelegt und in Navigations-Readmes verlinkt.
   - `implementation_plan.md` um Kapitel 44 und `docs/00-MASTER-ARCHITECTURE-PLAN.md` um §49.24 strikt additiv erweitert.
   - `docs/implementation-traceability.json` mit neuem SHA-256 LF Hash aktualisiert (`test_implementation_plan_sha256_matches_traceability` PASS).
   - `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json` (< 140 Zeilen) synchronisiert (`test_swarm_and_architecture_memory_sync.py` 9/9 PASS).
   - Unabhängige Abnahme durch `@egm-verifier` (Gates A–D erfüllt).

---

## 3. Disjunkte Datei-Claims (Single-Writer)

- **Track T1 (`@rust-leiter`):** `rust_controller/src/*`, `rust_controller/tests/*`, `crates/*`.
- **Track T2 (`@flash-fw-deps-check`):** `scripts/ops/sui_online_state_hydrator.py`, `scripts/movy_dual_solver_sync_orchestrator.py`, Systemd-Units auf Node 1 & Node 2.
- **Track T3 (`@graph-leiter`):** `edge_memory/*`, Kùzu CPG Skripte, Neo4j Abfragen.
- **Track T4 (`@math-leiter`):** `research/quality_atlas/*`, `src/sui_audit_workflow/nonlinear_graph_engine.py`.
- **Track T5 (`@azure-deploy-sync` & `@egm-verifier`):** SSOT-Pläne (`docs/plans/sections/CAP43*`, `docs/plans/stages/STAGE-22*`, `implementation_plan.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md`, `docs/memory/*`, `docs/implementation-traceability.json`).

---

## 4. Multi-Role & Dual-GCP Systemarchitektur (Mermaid)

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
