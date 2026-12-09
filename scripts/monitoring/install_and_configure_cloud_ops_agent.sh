#!/usr/bin/env bash
# ==============================================================================
# install_and_configure_cloud_ops_agent.sh
# Project SHADOW — Automated Google Cloud Ops Agent Deployment & Modernization
# Enforces Zero-Belobog configuration and UCB1/Movy telemetry ingestion.
# ==============================================================================

set -euo pipefail

DRY_RUN=0
SKIP_BILLING_CHECK=0
for arg in "$@"; do
    case "${arg}" in
        --dry-run) DRY_RUN=1 ;;
        --skip-billing-check) SKIP_BILLING_CHECK=1 ;;
        *)
            echo "Unknown argument: ${arg}" >&2
            exit 2
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONFIG_SOURCE="${WORKSPACE_ROOT}/config/cloud-ops-agent-config.yaml"
TARGET_CONFIG="/etc/google-cloud-ops-agent/config.yaml"

validate_ops_agent_yaml() {
    local cfg_file="$1"
    if command -v python3 >/dev/null 2>&1; then
        if python3 -c "import yaml" >/dev/null 2>&1; then
            python3 - "$cfg_file" <<'PY'
import sys, yaml
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    cfg = yaml.safe_load(fh)
if not isinstance(cfg, dict) or "logging" not in cfg or "metrics" not in cfg:
    raise SystemExit("Invalid Ops Agent YAML: expected top-level 'logging' and 'metrics' keys")
print(f"[+] YAML validated cleanly: {sys.argv[1]}")
PY
            return 0
        fi
    fi
    grep -q "^logging:" "$cfg_file" && grep -q "^metrics:" "$cfg_file"
    echo "[+] Basic Ops Agent YAML section check passed: ${cfg_file}"
}

echo "=== [1/4] Checking Google Cloud Ops Agent Installation ==="
if [[ ! -f "${CONFIG_SOURCE}" ]]; then
    echo "[-] Error: Config source not found at ${CONFIG_SOURCE}"
    exit 1
fi
validate_ops_agent_yaml "${CONFIG_SOURCE}"
if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "[+] Dry-run complete: validated ${CONFIG_SOURCE} without host changes."
    exit 0
fi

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
if [[ ! -f "${CONFIG_SOURCE}" ]]; then
    echo "[-] Error: Config source not found at ${CONFIG_SOURCE}"
    exit 1
fi

sudo mkdir -p /etc/google-cloud-ops-agent
if [[ -f "${TARGET_CONFIG}" ]]; then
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
    otel_cpu_line="$(ps -C otelopscol -o pid=,pcpu=,comm= --no-headers 2>/dev/null | head -n 1 || true)"
    if [[ -n "${otel_cpu_line}" ]]; then
        echo "[*] otelopscol process: ${otel_cpu_line}"
        otel_cpu_int="$(printf '%s' "${otel_cpu_line}" | awk '{printf "%d", $2}')"
        if [[ "${otel_cpu_int:-0}" -ge 25 ]]; then
            echo "[!] Warning: otelopscol CPU is ${otel_cpu_int}% (>=25%); check metrics pipeline & journal." >&2
        fi
    fi
    if [[ "${SKIP_BILLING_CHECK}" -eq 0 ]] && command -v journalctl >/dev/null 2>&1; then
        if journalctl -u google-cloud-ops-agent-opentelemetry-collector -n 30 --no-pager 2>/dev/null | grep -qiE "PermissionDenied|requires billing to be enabled"; then
            echo "[!] Warning: otelopscol metrics exporter reported PermissionDenied (GCP billing disabled on project); metrics batches will drop until billing is enabled or metrics export is disabled." >&2
        fi
    fi
else
    echo "[-] Warning: google-cloud-ops-agent.service failed to start. Journal output:"
    sudo journalctl -xeu google-cloud-ops-agent.service --no-pager -n 20 || true
    exit 1
fi

echo "=== Cloud Ops Agent configuration complete! ==="
