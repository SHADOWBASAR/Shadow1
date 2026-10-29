# outputs.tf — Declarative Output Endpoints for Project SHADOW

output "gcp_bigquery_dataset" {
  description = "The BigQuery dataset hosting the Dual Graph and Sophia III memory."
  value       = google_bigquery_dataset.shadow_asi_arch.dataset_id
}

output "gcs_artifact_bucket" {
  description = "Google Cloud Storage bucket hosting zero-token shared context and bootstrap artifacts."
  value       = "gs://${google_storage_bucket.asi_arch_artifacts.name}"
}

output "gcp_vpc_connector_id" {
  description = "The Serverless VPC Access Connector ID used by Cloud Run."
  value       = google_vpc_access_connector.shadow_connector.id
}

output "cloud_run_research_swarm_service" {
  description = "The Cloud Run Research Swarm service name."
  value       = google_cloud_run_v2_service.adk_research_swarm.name
}

output "cloud_run_rust_coder_service" {
  description = "The Cloud Run Rust Coder service name."
  value       = google_cloud_run_v2_service.adk_rust_coder.name
}

output "azure_vm1_belobog_prover_ip" {
  description = "Private IP of VM 1 (Belobog, Move Prover, Z3/cvc5, Certora)."
  value       = azurerm_network_interface.vm1_nic.private_ip_address
}

output "azure_vm2_parallax_fork_ip" {
  description = "Private IP of VM 2 (PARALLAX sui-fork, Revela, shadow-rust-controller)."
  value       = azurerm_network_interface.vm2_nic.private_ip_address
}

output "azure_vm3_spot_burst_ip" {
  description = "Private IP of VM 3 (Optional Spot Burst Worker)."
  value       = var.enable_spot_vm3 ? azurerm_network_interface.vm3_nic[0].private_ip_address : "disabled"
}
