# variables.tf — Input Variables for Project SHADOW Hybrid Infrastructure

variable "gcp_project_id" {
  description = "The primary Google Cloud project ID for data, zero-token memory, BigQuery, and ADK Cloud Run."
  type        = string
  default     = "shadow-511912"
}

variable "gcp_secondary_project_id" {
  description = "Secondary Google Cloud project ID for fallback and redundancy."
  type        = string
  default     = "shadow-9cd16"
}

variable "gcp_region" {
  description = "Google Cloud region for Cloud Run, VPC Connector, and BigQuery."
  type        = string
  default     = "europe-west3"
}

variable "gcp_zone" {
  description = "Google Cloud primary compute zone."
  type        = string
  default     = "europe-west3-a"
}

variable "azure_location" {
  description = "Azure primary region for high-memory compute VMs (Germany West Central or West Europe)."
  type        = string
  default     = "germanywestcentral"
}

variable "azure_resource_group_name" {
  description = "Azure resource group name hosting heavy compute nodes."
  type        = string
  default     = "rg-shadow-sec-prod"
}

variable "azure_vm_admin_username" {
  description = "Admin username for Azure Linux VMs."
  type        = string
  default     = "shadowadmin"
}

variable "ssh_public_key_path" {
  description = "Path to the SSH public key for VM authentication."
  type        = string
  default     = "~/.ssh/id_rsa.pub"
}

variable "enable_spot_vm3" {
  description = "Flag to enable the optional Spot Burst Worker VM 3 (16 vCPU / 32 GB RAM)."
  type        = bool
  default     = false
}
