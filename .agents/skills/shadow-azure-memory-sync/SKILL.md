---
name: shadow-azure-memory-sync
description: Activate when syncing Cosmos DB cosmosdbshadow22220783ba, indexing 768-d/1536-d vectors into Foundry IQ aisearchshadow22220783ba, managing Dual-Azure v25.0 nodes (shadow-azure-primary 20.91.202.61 & gcp-spot-recovery 48.217.232.252), or referencing historical archives (40.90.237.97 / 20.55.83.42 deallocated).
---

# SHADOW Azure 3-Layer Deploy, Cosmos DB, Foundry IQ & Multi-Editor Sync Skill

## Verified Cloud Endpoints & Schemas (`#343` Verified)
1. **Azure Cosmos DB (`shadow-memory-cosmos`, RG `shadow`, DB `agent-memory`, Entra-ID Only):**
   - Containers & PartitionKeys: `plan_chunks` (`/project`), `decisions` (`/project`), `progress` (`/project`), **`sessions` (`/agentId` — mandatory!)**.
2. **Microsoft Foundry IQ / Azure AI Search (`shadow-memory-search`, Index `shadow-plan`):**
   - Embedding endpoint: **`https://shadow1-resource.cognitiveservices.azure.com`** (`text-embedding-3-small`, `1536`-d HNSW Cosine -> field `contentVector`; NEVER `.openai.azure.com`!).
   - Upload in `100`-doc batches via `python scripts/ops/sync_swarm_and_architecture_memory.py --export-jsonl-chunks --sync-cosmos --sync-foundry-iq --live`.
3. **Active v25.0 Dual-Azure Topology (supersedes historical `40.90.237.97`, `20.55.83.42`, and Dual-GCP):**
   - **Node 1 (`shadow-azure-primary`, `20.91.202.61`, Sub `0783ba1b-973f-4a99-aede-3fb021c85285`, RG `shadow2222`, `swedencentral`):** Spot+Persistent Managed SSDs (`Detach`: `/srv/shadow` + `/mnt/shadow-expansion`), `SHADOW_NODE_ROLE=azure_primary_multirole`, Cosmos `cosmosdbshadow22220783ba`, Foundry IQ `aisearchshadow22220783ba` / `ersin-0014-resource`, Log Analytics `log-shadowsdsd-vnseyws44exd2`, App Insights `appi-shadowsdsd-3827`.
   - **Node 2 (`gcp-spot-recovery`, `48.217.232.252`, Sub `2e679eef-e7ea-4de6-a5b5-bf30e06acca9`, RG `AZURE-SIGNUP-RG`, `eastus`, `Standard_E8ds_v4`):** `SHADOW_NODE_ROLE=azure_heavy_verifier` (`0x movy sui fuzz`, all 9 non-fuzz Movy subcommands active).
   - **Edge & LAN:** Jetson Orin `or@192.168.178.36` (USB `10.42.0.61`), Linux Network PC `ff@192.168.178.41`.
4. **Fast `<300`-Token Code/Architecture Query (Use Instead of Reading 20 Files!):**
   - `python scripts/ops/sync_swarm_and_architecture_memory.py --query "<symbol|module|framework>"`
