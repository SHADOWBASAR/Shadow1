#!/usr/bin/env bash
# Create the Shadow heavy worker VM when an eligible region + available SKU exist.
# This subscription (MSDN/Visual Studio) currently blocks B4ms/B8ms (capacity) and
# westeurope (region not accepting new customers). Set REGION/SIZE to an available pair,
# then run. Frameworks are installed afterwards via `az vm run-command` (avoids the
# Windows az-CLI --custom-data encoding bug). Auto-shutdown is set to cap cost.
set -euo pipefail

RG="${RG:-shadow-heavy}"
REGION="${REGION:-germanywestcentral}"
SIZE="${SIZE:-Standard_B8ms}"          # 8 vCPU / 32 GB; within the 10-vCPU regional quota
VM="${VM:-shadow-worker}"
SHUTDOWN_UTC="${SHUTDOWN_UTC:-1900}"   # daily auto-shutdown

az group create -n "$RG" -l "$REGION" -o none
az vm create -g "$RG" -n "$VM" \
  --image Ubuntu2204 --size "$SIZE" \
  --admin-username shadowadmin --generate-ssh-keys \
  --public-ip-sku Standard --os-disk-size-gb 64 --nsg-rule SSH \
  --tags project=shadow purpose=heavy-worker -o table

az vm auto-shutdown -g "$RG" -n "$VM" --time "$SHUTDOWN_UTC" -o table

# Install pinned frameworks on the running VM (public releases only, offline-safe).
az vm run-command invoke -g "$RG" -n "$VM" --command-id RunShellScript \
  --scripts @"$(dirname "$0")/vm_install_frameworks.sh"

echo "worker ready. Deallocate when idle:  az vm deallocate -g $RG -n $VM"
