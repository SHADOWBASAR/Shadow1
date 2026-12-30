# STAGE-24 (`PKG-128` / `SHADOW v25.0`): Dual-Azure Spot-SSD, 9-DB-Memory, Foundry IQ & OpenClaw-Nodes

**Stand:** 2026-12-20  
**Paket:** `PKG-128` (`STAGE-24`, `SHADOW v25.0`)  
**Status:** Architektur-, Topologie- und SSOT-Dokumentation aktualisiert (`source` / `CI` / `VM runtime` strikt getrennt; `E2=0`, `E3=0`, `full_loop_accepted=false`)  
**Querverweis:** [docs/BACKUP_AND_GRAPH_LOCATIONS_20261220.md](../../BACKUP_AND_GRAPH_LOCATIONS_20261220.md)

## 1. 4-Knoten- & 9-Datenbank-Architektur (`v25.0`)

```mermaid
flowchart TD
    subgraph Nodes["4-Knoten-Ausfuehrungsverbund (SHADOW v25.0)"]
        N1["Node 1: shadow-azure-primary (20.91.202.61) - swedencentral, Spot Deallocate, 128G+256G+256G SSD"]
        N2["Node 2: gcp-spot-recovery (48.217.232.252) - eastus, Standard_E8ds_v4 8vCPU/64GiB"]
        N3["Node 3: Jetson Orin (or@192.168.178.36) - CUDA 13.2 8-Op Leontief + UCB1 Push"]
        N4["Node 4: Netzwerk-PC (ff@192.168.178.41) - Linux Neo4j :7687, Holo-VSA & Archiv-Graphen"]
    end

    N1 -->|"azure_primary_multirole: 10 Movy (6x sui fuzz + 9 Non-Fuzz), PARALLAX :9002, Pyth 149B"| DB
    N2 -->|"azure_heavy_verifier: 0x fuzz, 9 Non-Fuzz Movy, Revela 625+, Skry 37, MoveScanner 6-IR, 4x sui-prover, PARALLAX :9002/:9006"| DB
    N3 -->|"CUDA 13.2 Priors Push"| N1
    N4 -->|"Archiv- & Holo-VSA-Abgleich"| N2

    subgraph DB["9 Datenbanken & Memory-Schichten"]
        D1["1. Neo4j 5.26"]
        D2["2. Cognee ECL"]
        D3["3. Sophia asi_arch_memory.db"]
        D4["4. Kuzu CPG (452k, unchanged_digest_skip)"]
        D5["5. Kuzu Memory (65 GiB) + Kuzu L2 (134k Arrow)"]
        D6["6. DuckDB/DuckPGQ (121 Tab. + 4 BQ-Views + Spanner cymbal)"]
        D7["7. PUMA/Graphnosis/QualityAtlas 4-Maps (.metta/.gai)"]
        D8["8. Azure Cosmos DB (cosmosdbshadow22220783ba)"]
        D9["9. Foundry IQ (aisearchshadow22220783ba) + Work IQ Connector"]
    end
```

### Knoten-Steckbriefe
- **Node 1 (`shadow-azure-primary`, `20.91.202.61`):** `Azure subscription 1` (`0783ba1b-973f-4a99-aede-3fb021c85285`, RG `shadow2222`, `swedencentral`). Spot-Priority (`evictionPolicy=Deallocate`) mit entkoppelten persistenten Managed SSDs (`deleteOption=Detach`: `128 GB` Boot + `256 GB` `disk-shadow-recovery-data` mit direkt restauriertem `200 GB` GCP-Spot-SSD-Image `033d4688...` & `resize2fs` auf `/srv/shadow` + `256 GB` `disk-shadow-recovery-worker` auf `/mnt/shadow-expansion`). Rolle: `SHADOW_NODE_ROLE=azure_primary_multirole` (alle 10 Movy-Subcommands inkl. `6x sui fuzz` + 9 Non-Fuzz-Tools mit Sui Mainnet gRPC -> PARALLAX `:9002` + Pyth Hermes / `149B` Pyth-Objekte).
- **Node 2 (`gcp-spot-recovery`, `48.217.232.252`):** `Azure subscription` (`2e679eef-e7ea-4de6-a5b5-bf30e06acca9`, RG `AZURE-SIGNUP-RG`, `eastus`, `Standard_E8ds_v4` `8 vCPU / 64 GiB`). Rolle: `SHADOW_NODE_ROLE=azure_heavy_verifier` (`0x movy sui fuzz`, **alle 9 Non-Fuzz-Movy-Subcommands aktiv**: `analysis export-repo-info`, `sui static-analysis`, `replay-seed`, `fuzz-one`, `trace-tx`, `test`, `build-deploy`, `call-graph`, `type-graph` + Revela `625+` & V1->V2 `W2_VERSION_SKEW` + Skry `37` Regeln + MoveScanner `6-IR` + Knowdit->Neo4j `:7687` + `4x sui-prover`/Boogie/Z3/cvc5 + voller Sui-CLI- & PARALLAX-Dual-Fork `:9002/:9006`).
- **Node 3 (`Jetson Orin`, `or@192.168.178.36`):** CUDA 13.2 8-Operator Leontief + UCB1 Push.
- **Node 4 (`Netzwerk-PC`, `ff@192.168.178.41`):** Dedizierter Linux-PC mit Neo4j `:7687`, Holo-VSA & Archiv-Graphen (`0` Last auf Windows-Steuerlaptop). GCP `cs-poc-ztew0bop6s0tpsplajemt7d` verbleibt als Billing-geschützte Snapshot-Referenz.

### Alle 9 Datenbanken & Memory-Schichten
1. **Neo4j 5.26**
2. **Cognee ECL**
3. **Sophia `asi_arch_memory.db`**
4. **Kùzu CPG** (`452k`, `unchanged_digest_skip`)
5. **Kùzu Memory** (`65 GiB`) & **Kùzu L2** (`134k` Arrow)
6. **DuckDB/DuckPGQ** (`121` Tab. + `4` BQ-Views + Spanner `cymbal`)
7. **PUMA / Graphnosis / QualityAtlas 4-Maps** (`.metta` / `.gai`)
8. **Azure Cosmos DB** (`cosmosdbshadow22220783ba` mit Spanner `cymbal`/`ECommerceGraph` + BigQuery `98` NDJSONs)
9. **Foundry IQ** (`aisearchshadow22220783ba`: `768-d` Spanner + `1536-d` BQ/AST) & **Work IQ Connector**

## 2. DevOps, OpenClaw-Nodes & Telemetrie
- **OpenClaw-Nodes:** Headless `openclaw-node.service` auf beiden Azure-VMs -> lokales Gateway `:18789` (Reverse-SSH).
- **Observability:** `AzureMonitorLinuxAgent` -> Log Analytics (`log-shadowsdsd-vnseyws44exd2` / `DefaultWorkspace-...-EUS`) & App Insights (`appi-shadowsdsd-3827` / `shadiw`) + Prometheus `:9101`.
- **CI / Quality-Gates:** `gh` CLI, `sonarqube-cli` (`SHADOWBASAR_Shadow1` PR `#3`) & Self-Hosted GitHub CI Runner.

## 3. Ehrliche Evidenztrennung (`source` vs. `CI` vs. `VM runtime`)
- **`source`:** Dokumentations- & SSOT-Aktualisierung auf Commit-Basis im Desktop-Checkout.
- **`CI`:** `scripts/indexing/build_plan_sections.py` sowie JSON-Validierung (`python -m json.tool`) sind vor Abschluss lokal auszuführen; entfernte CI-Läufe werden nicht ohne Lauf-ID behauptet.
- **`VM runtime`:** Ziel-Topologie und Rollenverteilung für Node 1 (`20.91.202.61`) und Node 2 (`48.217.232.252`) dokumentiert; unabhängiger Live-Witness steht aus.
- **Gates:** `E2=0`, `E3=0`, `full_loop_accepted=false`.
