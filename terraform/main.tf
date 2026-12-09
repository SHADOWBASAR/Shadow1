# ==============================================================================
# PROJECT SHADOW — HYBRID DECLARATIVE INFRASTRUCTURE (TERRAFORM)
# Architecture: Azure Compute (High RAM) + Google Cloud (Zero-Token Data & ADK)
# Primary GCP Project: shadow-511912 (europe-west3)
# Primary Azure Region: germanywestcentral (rg-shadow-sec-prod)
# ==============================================================================

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.30.0"
    }
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.100.0"
    }
  }
}

# ------------------------------------------------------------------------------
# PROVIDER CONFIGURATIONS
# ------------------------------------------------------------------------------

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
  zone    = var.gcp_zone
  default_labels = {
    system     = "shadow-asi-arch"
    datacloud  = "antigravity"
    managed_by = "terraform"
  }
}

provider "azurerm" {
  features {
    resource_group {
      prevent_deletion_if_contains_resources = false
    }
  }
}

# ==============================================================================
# GOOGLE CLOUD PLATFORM (DATA LAYER & ZERO-TOKEN MEMORY)
# Zero database costs on Azure! All property graphs, episodic trajectories, and
# artifacts flow directly to GCP BigQuery, GCS, and local Kùzu / Graphnosis .gai.
# ==============================================================================

# 1. IAM Service Account & Role Bindings for Swarm & Cloud Code Assist
resource "google_service_account" "shadow_swarm_sa" {
  account_id   = "shadow-swarm-sa"
  display_name = "Shadow Swarm Core Service Account (ADC & ADK)"
  description  = "Service account used by Cloud Run, Cloud Code Assist, and Vertex AI ADK Swarm."
}

# Cloud AI Companion (Cloud Code Assist) Role Binding
resource "google_project_iam_member" "cloudaicompanion_user" {
  project = var.gcp_project_id
  role    = "roles/cloudaicompanion.user"
  member  = "serviceAccount:${google_service_account.shadow_swarm_sa.email}"
}

# Vertex AI User Role Binding
resource "google_project_iam_member" "vertex_ai_user" {
  project = var.gcp_project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.shadow_swarm_sa.email}"
}

# BigQuery Least-Privilege Role Bindings (Job execution + scoped dataset dataEditor)
resource "google_project_iam_member" "bigquery_job_user" {
  project = var.gcp_project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.shadow_swarm_sa.email}"
}

resource "google_bigquery_dataset_iam_member" "shadow_asi_arch_data_editor" {
  project    = var.gcp_project_id
  dataset_id = google_bigquery_dataset.shadow_asi_arch.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.shadow_swarm_sa.email}"
}

# Storage Object Least-Privilege Role Binding (Scoped to artifact bucket, no project-wide admin)
resource "google_storage_bucket_iam_member" "asi_arch_artifacts_object_user" {
  bucket = google_storage_bucket.asi_arch_artifacts.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.shadow_swarm_sa.email}"
}

# 2. BigQuery Dataset & Tables (Memory Layers 1 & 2)
resource "google_bigquery_dataset" "shadow_asi_arch" {
  dataset_id                  = "shadow_asi_arch"
  friendly_name               = "SHADOW ASI Architecture & Dual Graph"
  description                 = "Contains Property Graph, Sophia III episodic memory, 4D triplet missions, and accumulation sequences."
  location                    = var.gcp_region
  default_table_expiration_ms = null
  labels = {
    datacloud = "antigravity"
  }
}

resource "google_bigquery_table" "dual_graph_nodes" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "dual_graph_nodes"
  description         = "Dual Graph Nodes across Program, State, Economic (NAVI Prime), and Causal maps."
  deletion_protection = false

  schema = jsonencode([
    { name = "node_id", type = "STRING", mode = "REQUIRED" },
    { name = "graph_plane", type = "STRING", mode = "REQUIRED" },
    { name = "map_layer", type = "STRING", mode = "REQUIRED" },
    { name = "node_label", type = "STRING", mode = "REQUIRED" },
    { name = "protocol_name", type = "STRING", mode = "REQUIRED" },
    { name = "package_version", type = "STRING", mode = "REQUIRED" },
    { name = "channel", type = "STRING", mode = "REQUIRED" },
    { name = "title", type = "STRING", mode = "REQUIRED" },
    { name = "properties_json", type = "STRING", mode = "REQUIRED" },
    { name = "content_sha256", type = "STRING", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "dual_graph_edges" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "dual_graph_edges"
  description         = "Dual Graph Edges (structural, upgrade, and 6 formal causal edges)."
  deletion_protection = false

  schema = jsonencode([
    { name = "edge_id", type = "STRING", mode = "REQUIRED" },
    { name = "source_id", type = "STRING", mode = "REQUIRED" },
    { name = "target_id", type = "STRING", mode = "REQUIRED" },
    { name = "edge_type", type = "STRING", mode = "REQUIRED" },
    { name = "channel", type = "STRING", mode = "REQUIRED" },
    { name = "properties_json", type = "STRING", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "sophia_iii_episodes" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "sophia_iii_episodes"
  description         = "Sophia III System-3 Episodic Trajectory Cache (~85% token and search reduction)."
  deletion_protection = false

  schema = jsonencode([
    { name = "episode_id", type = "STRING", mode = "REQUIRED" },
    { name = "topology_hash", type = "STRING", mode = "REQUIRED" },
    { name = "invariant_id", type = "STRING", mode = "REQUIRED" },
    { name = "target_descriptor", type = "STRING", mode = "REQUIRED" },
    { name = "verdict", type = "STRING", mode = "REQUIRED" },
    { name = "confidence", type = "FLOAT64", mode = "REQUIRED" },
    { name = "tokens_saved_estimate", type = "INT64", mode = "REQUIRED" },
    { name = "hit_count", type = "INT64", mode = "REQUIRED" },
    { name = "cot_trajectory_summary", type = "STRING", mode = "REQUIRED" },
    { name = "puma_symbolic_rule", type = "STRING", mode = "NULLABLE" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "triplet_4d_missions" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "triplet_4d_missions"
  description         = "4D Triplet-Matrix missions (Tier 1 same-channel, Tier 2 causal chains, Tier 3 cross-channel + Version Diff)."
  deletion_protection = false

  schema = jsonencode([
    { name = "mission_id", type = "STRING", mode = "REQUIRED" },
    { name = "tier", type = "STRING", mode = "REQUIRED" },
    { name = "producer_class", type = "STRING", mode = "REQUIRED" },
    { name = "propagator_class", type = "STRING", mode = "REQUIRED" },
    { name = "monetizer_class", type = "STRING", mode = "REQUIRED" },
    { name = "shared_channel", type = "STRING", mode = "REQUIRED" },
    { name = "target_protocol", type = "STRING", mode = "REQUIRED" },
    { name = "old_package_version", type = "STRING", mode = "REQUIRED" },
    { name = "new_package_version", type = "STRING", mode = "REQUIRED" },
    { name = "oracle_invariant_spec", type = "STRING", mode = "REQUIRED" },
    { name = "assigned_framework", type = "STRING", mode = "REQUIRED" },
    { name = "bounty_quality_score", type = "FLOAT64", mode = "REQUIRED" },
    { name = "bandit_ucb_score", type = "FLOAT64", mode = "REQUIRED" },
    { name = "status", type = "STRING", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "accumulation_sequences" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "accumulation_sequences"
  description         = "Multi-window accumulation tracker and micro-drain sequence families from doc_07."
  deletion_protection = false

  schema = jsonencode([
    { name = "sequence_family", type = "STRING", mode = "REQUIRED" },
    { name = "temporal_window", type = "STRING", mode = "REQUIRED" },
    { name = "runs", type = "INT64", mode = "REQUIRED" },
    { name = "state_versions", type = "STRING", mode = "REPEATED" },
    { name = "cumulative_value_delta", type = "FLOAT64", mode = "REQUIRED" },
    { name = "cumulative_reserve_delta", type = "FLOAT64", mode = "REQUIRED" },
    { name = "cumulative_share_drift", type = "FLOAT64", mode = "REQUIRED" },
    { name = "cumulative_debt_drift", type = "FLOAT64", mode = "REQUIRED" },
    { name = "oracle_age_and_deviation", type = "FLOAT64", mode = "REQUIRED" },
    { name = "rounding_remainder_sum", type = "INT64", mode = "REQUIRED" },
    { name = "net_anomalous_extraction", type = "FLOAT64", mode = "REQUIRED" },
    { name = "reproducibility_score", type = "FLOAT64", mode = "REQUIRED" },
    { name = "reproduced_on_fork", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "escalated_to_argon", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "swarm_system_registry" {
  dataset_id          = google_bigquery_dataset.shadow_asi_arch.dataset_id
  table_id            = "swarm_system_registry"
  description         = "Universal Zero-Relearning Swarm Architecture & System Registry metadata table."
  deletion_protection = false

  schema = jsonencode([
    { name = "registry_id", type = "STRING", mode = "REQUIRED" },
    { name = "version", type = "STRING", mode = "REQUIRED" },
    { name = "project_name", type = "STRING", mode = "REQUIRED" },
    { name = "manifest_sha256", type = "STRING", mode = "REQUIRED" },
    { name = "layers_count", type = "INT64", mode = "REQUIRED" },
    { name = "defect_classes_count", type = "INT64", mode = "REQUIRED" },
    { name = "tier1_triplets_count", type = "INT64", mode = "REQUIRED" },
    { name = "verification_frameworks_count", type = "INT64", mode = "REQUIRED" },
    { name = "agent_roles_count", type = "INT64", mode = "REQUIRED" },
    { name = "gcs_registry_uri", type = "STRING", mode = "REQUIRED" },
    { name = "gcs_bootstrap_guide_uri", type = "STRING", mode = "REQUIRED" },
    { name = "registry_json", type = "STRING", mode = "REQUIRED" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

# 3. GCS Artifact Bucket (Zero-Token Shared Context & Bootstrap Cache)
resource "google_storage_bucket" "asi_arch_artifacts" {
  name                        = "shadow-511912-asi-arch-artifacts"
  location                    = var.gcp_region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true

  versioning {
    enabled = true
  }

  lifecycle_rule {
    action {
      type = "Delete"
    }
    condition {
      age        = 90
      with_state = "ARCHIVED"
    }
  }

  labels = {
    datacloud = "antigravity"
  }
}

# 4. GCP Networking: VPC, Subnet & Serverless VPC Connector
resource "google_compute_network" "shadow_vpc" {
  name                    = "shadow-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "shadow_subnet" {
  name                     = "shadow-subnet-europe-west3"
  ip_cidr_range            = "10.10.0.0/20"
  region                   = var.gcp_region
  network                  = google_compute_network.shadow_vpc.id
  private_ip_google_access = true
}

resource "google_vpc_access_connector" "shadow_connector" {
  name          = "shadow-vpc-connector"
  region        = var.gcp_region
  network       = google_compute_network.shadow_vpc.name
  ip_cidr_range = "10.10.16.0/28"
  min_instances = 2
  max_instances = 10
  machine_type  = "f1-micro"
}

# 5. Cloud Run: ADK Research & Orchestrator Swarm Service
resource "google_cloud_run_v2_service" "adk_research_swarm" {
  name     = "shadow-adk-research-swarm"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.shadow_swarm_sa.email

    vpc_access {
      connector = google_vpc_access_connector.shadow_connector.id
      egress    = "ALL_TRAFFIC"
    }

    scaling {
      min_instance_count = 1
      max_instance_count = 10
    }

    containers {
      image = "${var.gcp_region}-docker.pkg.dev/${var.gcp_project_id}/shadow-artifacts/shadow-adk-research-swarm:latest"

      resources {
        limits = {
          cpu    = "2"
          memory = "4Gi"
        }
      }

      env {
        name  = "CLOUDSDK_METRICS_ENVIRONMENT"
        value = "datacloud.antigravity"
      }
      env {
        name  = "SHADOW_PRIMARY_GCP_PROJECT"
        value = var.gcp_project_id
      }
      env {
        name  = "SHADOW_GCP_REGION"
        value = var.gcp_region
      }
    }
  }

  labels = {
    datacloud = "antigravity"
    role      = "orchestrator"
  }
}

# 6. Cloud Run: Autonomous Rust & Move Coding Swarm Service
resource "google_cloud_run_v2_service" "adk_rust_coder" {
  name     = "shadow-adk-rust-coder"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.shadow_swarm_sa.email

    vpc_access {
      connector = google_vpc_access_connector.shadow_connector.id
      egress    = "ALL_TRAFFIC"
    }

    scaling {
      min_instance_count = 1
      max_instance_count = 5
    }

    containers {
      image = "${var.gcp_region}-docker.pkg.dev/${var.gcp_project_id}/shadow-artifacts/shadow-adk-rust-coder:latest"

      resources {
        limits = {
          cpu    = "4"
          memory = "8Gi"
        }
      }

      env {
        name  = "CLOUDSDK_METRICS_ENVIRONMENT"
        value = "datacloud.antigravity"
      }
      env {
        name  = "SHADOW_PRIMARY_GCP_PROJECT"
        value = var.gcp_project_id
      }
    }
  }

  labels = {
    datacloud = "antigravity"
    role      = "rust-coder"
  }
}

# ==============================================================================
# AZURE COMPUTE LAYER (HIGH-MEMORY COMPUTE NODES)
# Zero database costs on Azure! Only raw VMs with attached OS/Data disks for
# running Belobog, Move Prover, Z3/cvc5, Revela, and PARALLAX sui-fork.
# ==============================================================================

resource "azurerm_resource_group" "shadow_rg" {
  name     = var.azure_resource_group_name
  location = var.azure_location
  tags = {
    Project   = "SHADOW"
    ManagedBy = "Terraform"
  }
}

resource "azurerm_virtual_network" "shadow_vnet" {
  name                = "shadow-azure-vnet"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.shadow_rg.location
  resource_group_name = azurerm_resource_group.shadow_rg.name
}

resource "azurerm_subnet" "heavy_compute_subnet" {
  name                 = "subnet-heavy-compute"
  resource_group_name  = azurerm_resource_group.shadow_rg.name
  virtual_network_name = azurerm_virtual_network.shadow_vnet.name
  address_prefixes     = ["10.0.1.0/24"]
}

resource "azurerm_network_security_group" "heavy_compute_nsg" {
  name                = "nsg-heavy-compute"
  location            = azurerm_resource_group.shadow_rg.location
  resource_group_name = azurerm_resource_group.shadow_rg.name

  # Allow gRPC from GCP VPC via WireGuard/Tunnel
  security_rule {
    name                       = "Allow-gRPC-From-Tunnel"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_ranges    = ["50051", "50052", "50053"]
    source_address_prefix      = "10.0.0.0/8"
    destination_address_prefix = "10.0.1.0/24"
  }

  # Allow SSH internal
  security_rule {
    name                       = "Allow-SSH-Internal"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = "10.0.0.0/8"
    destination_address_prefix = "10.0.1.0/24"
  }
}

# --- VM 1: Belobog, Move Prover, Move Auditor, Z3/cvc5, Certora Node ---
resource "azurerm_network_interface" "vm1_nic" {
  name                = "nic-shadow-vm1"
  location            = azurerm_resource_group.shadow_rg.location
  resource_group_name = azurerm_resource_group.shadow_rg.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.heavy_compute_subnet.id
    private_ip_address_allocation = "Static"
    private_ip_address            = "10.0.1.4"
  }
}

resource "azurerm_network_interface_security_group_association" "vm1_nsg_assoc" {
  network_interface_id      = azurerm_network_interface.vm1_nic.id
  network_security_group_id = azurerm_network_security_group.heavy_compute_nsg.id
}

resource "azurerm_linux_virtual_machine" "vm1_belobog_prover" {
  name                  = "shadow-vm1-belobog-prover"
  resource_group_name   = azurerm_resource_group.shadow_rg.name
  location              = azurerm_resource_group.shadow_rg.location
  size                  = "Standard_D8s_v5" # 8 vCPUs, 32 GB RAM
  admin_username        = var.azure_vm_admin_username
  network_interface_ids = [azurerm_network_interface.vm1_nic.id]

  admin_ssh_key {
    username   = var.azure_vm_admin_username
    public_key = file(var.ssh_public_key_path)
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
    disk_size_gb         = 256
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts-gen2"
    version   = "latest"
  }

  tags = {
    Role      = "Belobog-Prover-Z3-Auditor"
    Framework = "Belobog,MoveProver,MoveAuditor,Z3,Certora"
  }
}

# --- VM 2: PARALLAX sui-fork, Revela Decompiler & shadow-rust-controller ---
resource "azurerm_network_interface" "vm2_nic" {
  name                = "nic-shadow-vm2"
  location            = azurerm_resource_group.shadow_rg.location
  resource_group_name = azurerm_resource_group.shadow_rg.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.heavy_compute_subnet.id
    private_ip_address_allocation = "Static"
    private_ip_address            = "10.0.1.5"
  }
}

resource "azurerm_network_interface_security_group_association" "vm2_nsg_assoc" {
  network_interface_id      = azurerm_network_interface.vm2_nic.id
  network_security_group_id = azurerm_network_security_group.heavy_compute_nsg.id
}

resource "azurerm_linux_virtual_machine" "vm2_parallax_fork" {
  name                  = "shadow-vm2-parallax-fork"
  resource_group_name   = azurerm_resource_group.shadow_rg.name
  location              = azurerm_resource_group.shadow_rg.location
  size                  = "Standard_D8s_v5" # 8 vCPUs, 32 GB RAM
  admin_username        = var.azure_vm_admin_username
  network_interface_ids = [azurerm_network_interface.vm2_nic.id]

  admin_ssh_key {
    username   = var.azure_vm_admin_username
    public_key = file(var.ssh_public_key_path)
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
    disk_size_gb         = 256
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts-gen2"
    version   = "latest"
  }

  tags = {
    Role      = "Parallax-Fork-Revela-RustController"
    Framework = "sui-fork,revela,rust-controller"
  }
}

# --- VM 3: Optional On-Demand Spot Burst Node (16 vCPU / 32 GB RAM) ---
resource "azurerm_network_interface" "vm3_nic" {
  count               = var.enable_spot_vm3 ? 1 : 0
  name                = "nic-shadow-vm3"
  location            = azurerm_resource_group.shadow_rg.location
  resource_group_name = azurerm_resource_group.shadow_rg.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.heavy_compute_subnet.id
    private_ip_address_allocation = "Static"
    private_ip_address            = "10.0.1.6"
  }
}

resource "azurerm_linux_virtual_machine" "vm3_spot_burst" {
  count                 = var.enable_spot_vm3 ? 1 : 0
  name                  = "shadow-vm3-spot-burst"
  resource_group_name   = azurerm_resource_group.shadow_rg.name
  location              = azurerm_resource_group.shadow_rg.location
  size                  = "Standard_D16s_v5" # 16 vCPUs, 32 GB RAM
  priority              = "Spot"
  eviction_policy       = "Delete"
  max_bid_price         = -1 # Pay up to standard on-demand price
  admin_username        = var.azure_vm_admin_username
  network_interface_ids = [azurerm_network_interface.vm3_nic[0].id]

  admin_ssh_key {
    username   = var.azure_vm_admin_username
    public_key = file(var.ssh_public_key_path)
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
    disk_size_gb         = 256
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts-gen2"
    version   = "latest"
  }

  tags = {
    Role      = "Spot-Burst-Worker"
    AutoClean = "True"
  }
}
