# Terraform Deployment Guide — Sovereign Dual-GCP Frankfurt Compute & Zero-Token Data Layer [Stand `2026-12-10`, `v22.1`]

> **Single Source of Truth (SSOT) für deklaratives Infrastruktur-Deployment in Projekt SHADOW**  
> **Workspace**: `C:\Users\User\Desktop\Shadow1\terraform`  
> **Topologie (`v22.1`)**: Primärer 12-vCPU Spot Fuzzing-Knoten (`shadow-spot-control`, `europe-west3-a`) + Sekundärer 8-vCPU Heavy Formal & Graph-Knoten (`instance-20261210-151437`, `europe-west3-b`) in Frankfurt (< 1ms Inter-VM). Azure (`40.90.237.97`) ist deallokiert / historisches Archiv. Telemetrie, Graph und Memory laufen über lokale SSD/SHM (`Kùzu`, `DuckPGQ`, `Neo4j 5.26`) und GCP-Speicher (`shadow_asi_arch`).

---

## 1. Architektur & Kostendisziplin

```mermaid
flowchart LR
    subgraph GCPFrankfurtCluster ["GCP Frankfurt Cluster (europe-west3, latency < 1ms)"]
        VM1["Node 1: shadow-spot-control (12 vCPU / 112 GiB RAM)\nFuzzing Core + 10x Movy nice 5 + PARALLAX 9002"]
        VM2["Node 2: instance-20261210-151437 (8 vCPU / 64 GiB RAM)\nsui-prover + z3/cvc5 + Neo4j 5.26 + Patched Fork 9006"]
    end

    subgraph InterVMLink ["Frankfurt High-Speed VPC Mesh"]
        Mesh["Direct VPC / Inter-VM Tunnel (< 1ms latency)"]
    end

    subgraph DataAndOracles ["Storage & Memory Layer"]
        KUZU["Kùzu CPG (78k) + L2 W1..W10 + DuckPGQ"]
        NEO["Neo4j 5.26 Community (Port 7687)"]
        SHM["SHM IPC (/dev/shm/shadow_ipc 32 GiB)"]
    end

    subgraph LocalEdge ["Edge & Local Workstations"]
        Jetson["Jetson Orin Nano (CUDA 13.2 29k Leontief)"]
        PC["LAN Heavy Prover / Boogie PC"]
    end

    VM1 <--> InterVMLink
    InterVMLink <--> VM2
    VM2 --> NEO
    VM1 --> SHM
    VM1 --> KUZU
    LocalEdge -.->|"Async Laptop Bridge"| VM1
```

### Warum 0 € Datenbankkosten auf Azure?
1. **Kein Cosmos DB, kein Azure SQL, keine teuren Managed Caches**: 
   Azure wird ausschließlich als rohe Recheninstanz (VMs mit ephemeralem Arbeitsspeicher für Concolic Fuzzing und SMT-Solving) genutzt.
2. **Alle Graphen und Episoden liegen in GCP & Lokal**: 
   - Der Property Graph liegt in **BigQuery** (`shadow-511912.shadow_asi_arch`).
   - Artefakte, Dekompilate und Invarianten liegen in **Google Cloud Storage** (`gs://shadow-511912-asi-arch-artifacts`).
   - Der System-3 Episodenspeicher liegt lokal in **SQLite / Kùzu / Graphnosis `.gai`** (Zero-Token Deduplizierung).

---

## 2. Vorbereitung & Authentifizierung

Stelle sicher, dass Terraform, Azure CLI (`az`) und Google Cloud SDK (`gcloud`) auf dem System verfügbar sind:

```powershell
# 1. Google Cloud Application Default Credentials (ADC) einloggen
gcloud auth application-default login --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/cloudaicompanion"
gcloud config set project shadow-511912

# 2. Azure CLI einloggen
az login
az account set --subscription "<DEINE_AZURE_SUBSCRIPTION_ID>"

# 3. SSH-Schlüssel prüfen (Standard: ~/.ssh/id_rsa.pub)
Test-Path "$HOME\.ssh\id_rsa.pub"
```

---

## 3. Deployment-Schritte

```powershell
cd C:\Users\User\Desktop\Shadow1\terraform

# 1. Terraform initialisieren (lädt Google- und AzureRM-Provider)
terraform init

# 2. Ausführungsplan prüfen
terraform plan -out=tfplan.binary

# 3. Infrastruktur deklarativ anwenden
terraform apply tfplan.binary
```

---

## 4. Bereitgestellte Ressourcen im Detail

### Google Cloud (`shadow-511912`, `europe-west3`)
- `google_bigquery_dataset.shadow_asi_arch`: Zentrales Dataset.
- 6 BigQuery-Tabellen: `dual_graph_nodes`, `dual_graph_edges`, `sophia_iii_episodes`, `triplet_4d_missions`, `accumulation_sequences`, `swarm_system_registry`.
- `google_storage_bucket.asi_arch_artifacts`: GCS-Bucket mit Versionierung und Lifecycle-Regeln.
- `google_compute_network.shadow_vpc` & `google_vpc_access_connector.shadow_connector`: Serverless VPC Egress für Cloud Run.
- `google_cloud_run_v2_service.adk_research_swarm` & `adk_rust_coder`: Containerisierte ADK Swarm Services.
- `google_service_account.shadow_swarm_sa`: IAM-Rollen für Cloud Code Assist, Vertex AI und BigQuery.

### Azure (`rg-shadow-sec-prod`, `germanywestcentral`)
- `shadow-azure-vnet` (`10.0.0.0/16`) & `subnet-heavy-compute` (`10.0.1.0/24`).
- `shadow-vm1-movy-prover` (`10.0.1.4`, `Standard_D8s_v5`): Führt Move Prover, Move Auditor, Z3/cvc5 und Certora aus.
- `shadow-vm2-parallax-fork` (`10.0.1.5`, `Standard_D8s_v5`): Führt PARALLAX `sui-fork`, Revela und den `shadow-rust-controller` gRPC-Daemon aus.
- `shadow-vm3-spot-burst` (`10.0.1.6`, optional `enable_spot_vm3 = true`): 16 vCPU Spot-Instanz für Sweep-Kampagnen über alle 389 Tier-2 Kausalketten.

---

## 5. Teardown / Zerstörung von Ressourcen

Um laufende VM-Kosten auf Azure sofort zu stoppen:

```powershell
# Nur die Azure VMs stoppen (ohne Löschung)
az vm deallocate --resource-group rg-shadow-sec-prod --name shadow-vm1-movy-prover
az vm deallocate --resource-group rg-shadow-sec-prod --name shadow-vm2-parallax-fork

# Oder gesamte Infrastruktur via Terraform abbauen
terraform destroy
```
