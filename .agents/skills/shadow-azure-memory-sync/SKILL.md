---
name: shadow-azure-memory-sync
description: Activate when deploying or staging on Azure VM 40.90.237.97, syncing Cosmos DB shadow-memory-cosmos, indexing 1536-d vectors into Foundry IQ shadow-memory-search, or updating DevOps/GitHub Wiki & Cross-Editor Ledgers.
---

# SHADOW Azure 3-Layer Deploy, Cosmos DB, Foundry IQ & Multi-Editor Sync Skill

## Verified Cloud Endpoints & Schemas (`#343` Verified)
1. **Azure Cosmos DB (`shadow-memory-cosmos`, RG `shadow`, DB `agent-memory`, Entra-ID Only):**
   - Containers & PartitionKeys: `plan_chunks` (`/project`), `decisions` (`/project`), `progress` (`/project`), **`sessions` (`/agentId` — mandatory!)**.
2. **Microsoft Foundry IQ / Azure AI Search (`shadow-memory-search`, Index `shadow-plan`):**
   - Embedding endpoint: **`https://shadow1-resource.cognitiveservices.azure.com`** (`text-embedding-3-small`, `1536`-d HNSW Cosine -> field `contentVector`; NEVER `.openai.azure.com`!).
   - Upload in `100`-doc batches via `python scripts/ops/sync_swarm_and_architecture_memory.py --export-jsonl-chunks --sync-cosmos --sync-foundry-iq --live`.
3. **Azure Heavy VM `shadow-control` (`40.90.237.97`, `SHADOW-CONTROL_GROUP`, `eastus` Zone `1`, `Standard_E8ds_v4` `8 vCPU / 64 GiB`):**
   - **3-Layer Isolation:** `/srv/shadow/ref` (RO `500 GB` PremiumV2 `/dev/sdc`), `/mnt/shadow-stage` (`265 GB` local NVMe staging/IPC `:19005/:19090/:19101`), `/opt/shadow/current` -> `/opt/shadow/releases/<sha>` + `/srv/shadow/prod` (`CPUQuota`/`MemoryMax` capped for 8 vCPUs).
   - **Tier-4 Operational Gate:** Require $\ge 24\text{ h}$ soak + `systemctl restart` + VM reboot parity before declaring Azure production-accepted.
4. **Fast `<300`-Token Code/Architecture Query (Use Instead of Reading 20 Files!):**
   - `python scripts/ops/sync_swarm_and_architecture_memory.py --query "<symbol|module|framework>"`
