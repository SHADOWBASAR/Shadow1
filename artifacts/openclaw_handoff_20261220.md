# OpenClaw Handoff (`SHADOW v25.0` / `PKG-128` / `STAGE-24`)

**Datum:** 2026-12-20  
**Scope:** Dual-Azure Spot-SSD, 9-DB-Memory, Foundry IQ, Work IQ Connector & Headless OpenClaw-Nodes  
**Querverweis:** [STAGE-24](../docs/plans/stages/STAGE-24-PKG-128-v25-0-dual-azure-spot-ssd-iq-openclaw.md) | [BACKUP_AND_GRAPH_LOCATIONS_20261220.md](../docs/BACKUP_AND_GRAPH_LOCATIONS_20261220.md)

## Knoten & OpenClaw-Topologie

```mermaid
flowchart LR
    GW["Lokales OpenClaw Gateway :18789"] <-->|"Reverse-SSH"| N1["shadow-azure-primary (20.91.202.61, openclaw-node.service)"]
    GW <-->|"Reverse-SSH"| N2["gcp-spot-recovery (48.217.232.252, openclaw-node.service)"]
    N3["Jetson Orin (192.168.178.36)"] -->|"CUDA 13.2 Leontief/UCB1"| N1
    N4["Netzwerk-PC (192.168.178.41)"] -->|"Neo4j :7687 & Holo-VSA"| N2
```

- **Node 1 (`shadow-azure-primary`, `20.91.202.61`):** `swedencentral`, Spot-Priority (`evictionPolicy=Deallocate`), `deleteOption=Detach` Managed SSDs (`128 GB` Boot + `256 GB` `/srv/shadow` + `256 GB` `/mnt/shadow-expansion`), `SHADOW_NODE_ROLE=azure_primary_multirole` (10 Movy-Subcommands inkl. `6x sui fuzz`, PARALLAX `:9002`, Pyth `149B`).
- **Node 2 (`gcp-spot-recovery`, `48.217.232.252`):** `eastus`, `Standard_E8ds_v4` (`8 vCPU / 64 GiB`), `SHADOW_NODE_ROLE=azure_heavy_verifier` (`0x movy sui fuzz`, 9 Non-Fuzz-Movy-Subcommands, Revela `625+`, Skry `37`, MoveScanner `6-IR`, Knowdit->Neo4j `:7687`, `4x sui-prover`, PARALLAX `:9002/:9006`).
- **Telemetrie & CI:** `AzureMonitorLinuxAgent` -> Log Analytics (`log-shadowsdsd-vnseyws44exd2` / `DefaultWorkspace-...-EUS`), App Insights (`appi-shadowsdsd-3827` / `shadiw`), Prometheus `:9101`, `gh` CLI, `sonarqube-cli` (`SHADOWBASAR_Shadow1` PR `#3`), Self-Hosted GitHub CI Runner.
- **Memory & IQ:** Cosmos DB (`cosmosdbshadow22220783ba`) + Foundry IQ (`aisearchshadow22220783ba`: `768-d` Spanner + `1536-d` BQ/AST) + Work IQ Connector.

## Evidenzstatus
- `E2=0`, `E3=0`, `full_loop_accepted=false` (unabhängiger Live-Witness offen).
