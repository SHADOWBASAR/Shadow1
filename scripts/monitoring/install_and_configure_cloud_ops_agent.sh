#!/usr/bin/env bash
# ==============================================================================
# install_and_configure_cloud_ops_agent.sh
# Project SHADOW — Automated Google Cloud Ops Agent Deployment & Modernization
# Enforces Zero-Belobog configuration and UCB1/Movy telemetry ingestion.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONFIG_SOURCE="${WORKSPACE_ROOT}/config/cloud-ops-agent-config.yaml"
TARGET_CONFIG="/etc/google-cloud-ops-agent/config.yaml"

echo "=== [1/4] Checking Google Cloud Ops Agent Installation ==="
if ! command -v systemctl >/dev/null 2>&1; then
    echo "[!] systemctl not found; non-systemd environment. Exiting."
    exit 0
fi

if ! dpkg -s google-cloud-ops-agent >/dev/null 2>&1; then
    echo "[*] google-cloud-ops-agent not detected. Installing via official Google Cloud repository..."
    curl -sSO https://dl.google.com/cloudagents/add-google-cloud-ops-agent-repo.sh
    bash add-google-cloud-ops-agent-repo.sh --also-install
    rm -f add-google-cloud-ops-agent-repo.sh
    echo "[+] google-cloud-ops-agent installed successfully."
else
    echo "[+] google-cloud-ops-agent is already installed."
fi

echo "=== [2/4] Deploying Zero-Belobog Ops Agent Configuration ==="
if [ ! -f "${CONFIG_SOURCE}" ]; then
    echo "[-] Error: Config source not found at ${CONFIG_SOURCE}"
    exit 1
fi

sudo mkdir -p /etc/google-cloud-ops-agent
if [ -f "${TARGET_CONFIG}" ]; then
    echo "[*] Backing up existing config to ${TARGET_CONFIG}.bak"
    sudo cp -f "${TARGET_CONFIG}" "${TARGET_CONFIG}.bak"
fi

sudo cp -f "${CONFIG_SOURCE}" "${TARGET_CONFIG}"
echo "[+] Copied ${CONFIG_SOURCE} -> ${TARGET_CONFIG}"

# Ensure directories for log receivers exist
sudo mkdir -p /var/log/shadow
sudo mkdir -p /mnt/disks/shadow-data/movy_runs
sudo mkdir -p /mnt/disks/shadow-data/Shadow1/artifacts/telemetry

echo "=== [3/4] Validating Configuration Syntax & Restarting Service ==="
sudo systemctl restart google-cloud-ops-agent.service

echo "=== [4/4] Verifying Service Health ==="
if systemctl is-active --quiet google-cloud-ops-agent.service; then
    echo "[+] google-cloud-ops-agent.service is active and running!"
    systemctl status google-cloud-ops-agent.service --no-pager -n 5 || true
else
    echo "[-] Warning: google-cloud-ops-agent.service failed to start. Journal output:"
    sudo journalctl -xeu google-cloud-ops-agent.service --no-pager -n 20 || true
    exit 1
fi

echo "=== Cloud Ops Agent configuration complete! ==="
