# Terraform Deployment Guide — Hybrid Azure Compute & GCP Zero-Token Data Layer

> **Single Source of Truth (SSOT) für deklaratives Infrastruktur-Deployment in Projekt SHADOW**  
> **Workspace**: `C:\Users\User\Desktop\Shadow1\terraform`  
> **Ziel**: Höchste Rechenleistung (32 GB RAM / 8 vCPU) auf Azure bei **0 € Datenbank- und Storage-Kosten auf Azure** durch strikte Delegierung von Telemetrie, Graph und Memory an Google Cloud (`shadow-511912`) und lokalen Speicher (`Kùzu` / `Graphnosis` `.gai`).

---

## 1. Architektur & Kostendisziplin

```mermaid
flowchart LR
    subgraph AzureCompute ["Azure Compute Layer (Rechenpower pur)"]
        VM1["VM 1: Belobog, Move Prover, Z3/cvc5, Certora<br>(Standard_D8s_v5: 8 vCPU / 32 GB RAM)<br>IP: 10.0.1.4"]
        VM2["VM 2: PARALLAX sui-fork, Revela, Rust Controller<br>(Standard_D8s_v5: 8 vCPU / 32 GB RAM)<br>IP: 10.0.1.5"]
        VM3["VM 3: Optional Spot Burst Worker<br>(Standard_D16s_v5: 16 vCPU / 32 GB RAM)<br>IP: 10.0.1.6"]
    end

    subgraph TunnelMesh ["Private VPC / VNet Tunnel"]
        Mesh["Direct VPC Egress / WireGuard / SSH"]
    end

    subgraph GCPDataLayer ["Google Cloud Layer (shadow-511912)"]
        CR1["Cloud Run: shadow-adk-research-swarm"]
        CR2["Cloud Run: shadow-adk-rust-coder"]
        BQ["BigQuery Property Graph (shadow_asi_arch)"]
        GCS["GCS Context Cache (shadow-511912-asi-arch-artifacts)"]
        VAI["Vertex AI / Gemini Enterprise / Code Assist"]
    end

    subgraph LocalCache ["Lokaler Entwickler-Host (16 GB)"]
        Local["FastMCP + Kùzu Graph + Sophia III SQLite (.gai)"]
    end

    AzureCompute -->|"Raw Run Telemetry / Crash Dumps"| Mesh
    Mesh --> GCPDataLayer
    GCPDataLayer -->|"Episodic Cache Sync"| LocalCache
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
- `shadow-vm1-belobog-prover` (`10.0.1.4`, `Standard_D8s_v5`): Führt Belobog, Move Prover, Move Auditor, Z3/cvc5 und Certora aus.
- `shadow-vm2-parallax-fork` (`10.0.1.5`, `Standard_D8s_v5`): Führt PARALLAX `sui-fork`, Revela und den `shadow-rust-controller` gRPC-Daemon aus.
- `shadow-vm3-spot-burst` (`10.0.1.6`, optional `enable_spot_vm3 = true`): 16 vCPU Spot-Instanz für Sweep-Kampagnen über alle 389 Tier-2 Kausalketten.

---

## 5. Teardown / Zerstörung von Ressourcen

Um laufende VM-Kosten auf Azure sofort zu stoppen:

```powershell
# Nur die Azure VMs stoppen (ohne Löschung)
az vm deallocate --resource-group rg-shadow-sec-prod --name shadow-vm1-belobog-prover
az vm deallocate --resource-group rg-shadow-sec-prod --name shadow-vm2-parallax-fork

# Oder gesamte Infrastruktur via Terraform abbauen
terraform destroy
```
