#!/usr/bin/env bash
# SHADOW v25.0 — Idempotent Bootstrap for Dual-Azure VMs
# (shadow-vm1 azure_primary_multirole 20.7.147.218 & shadow-vm2 azure_heavy_verifier 20.84.49.17 (basar.ersin5))
# Installs/configures systemd units for OpenClaw node, Rust controller,
# Movy orchestrator, Leontief/UCB loop, Prometheus :9101 healthcheck,
# gh CLI, sonarqube-cli (sonar), and GitHub Actions self-hosted runner instructions.
# ZERO secrets hardcoded — pass tokens via environment at runtime.
set -euo pipefail

SHADOW_ROLE="${SHADOW_NODE_ROLE:-azure_primary_multirole}"
SHADOW_USER="${SHADOW_USER:-azureuser}"
SHADOW_ROOT="${SHADOW_ROOT:-/srv/shadow/prod}"
SHADOW_CURRENT="${SHADOW_CURRENT:-/srv/shadow/prod/repo}"
SHADOW_IPC_DIR_VAL="${SHADOW_IPC_DIR:-/srv/shadow/prod/ipc}"
OPENCLAW_GATEWAY_PORT="${OPENCLAW_GATEWAY_PORT:-18789}"
OPENCLAW_NODE_ID="${OPENCLAW_NODE_ID:-$(hostname -s)}"
PROM_PORT="${SHADOW_PROMETHEUS_PORT:-9101}"
SYSTEMD_DIR="/etc/systemd/system"

if [[ "$(id -u)" -ne 0 ]]; then
  SUDO="sudo"
else
  SUDO=""
fi

echo "[bootstrap] role=${SHADOW_ROLE} user=${SHADOW_USER} root=${SHADOW_ROOT}"

# 1. Verify CLI prerequisites (non-destructive)
for cmd in gh sonar openclaw python3 curl jq; do
  if command -v "${cmd}" >/dev/null 2>&1; then
    echo "[ok] ${cmd}: $(command -v "${cmd}")"
  else
    echo "[missing] ${cmd} — install before starting services"
  fi
done

# 2. Ensure persistent SSD & SHM directories exist
${SUDO} mkdir -p "${SHADOW_ROOT}/logs" "${SHADOW_ROOT}/data" "${SHADOW_IPC_DIR_VAL}" /dev/shm/shadow_ipc
${SUDO} chown -R "${SHADOW_USER}:${SHADOW_USER}" "${SHADOW_IPC_DIR_VAL}" /dev/shm/shadow_ipc || true

# 3. openclaw-node.service (reverse-SSH tunnel connects local 127.0.0.1:18789 to owner's OpenClaw Gateway)
${SUDO} tee "${SYSTEMD_DIR}/openclaw-node.service" >/dev/null <<EOF
[Unit]
Description=SHADOW OpenClaw Headless Node (${OPENCLAW_NODE_ID} -> gateway 127.0.0.1:${OPENCLAW_GATEWAY_PORT})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${SHADOW_USER}
Environment=OPENCLAW_GATEWAY_URL=ws://127.0.0.1:${OPENCLAW_GATEWAY_PORT}
Environment=SHADOW_NODE_ROLE=${SHADOW_ROLE}
ExecStart=/usr/bin/env openclaw node run --host 127.0.0.1 --port ${OPENCLAW_GATEWAY_PORT} --no-tls --node-id ${OPENCLAW_NODE_ID}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# 4. shadow-rust-controller.service (28 bound local crates + UCB1 + Leontief + Prometheus :9101)
${SUDO} tee "${SYSTEMD_DIR}/shadow-rust-controller.service" >/dev/null <<EOF
[Unit]
Description=SHADOW Rust Controller (${SHADOW_ROLE})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${SHADOW_USER}
WorkingDirectory=${SHADOW_CURRENT}
Environment=SHADOW_NODE_ROLE=${SHADOW_ROLE}
Environment=SHADOW_IPC_DIR=${SHADOW_IPC_DIR_VAL}
Environment=SHADOW_PRIMARY_HOST=20.7.147.218
Environment=SHADOW_HEAVY_VERIFIER_HOST=20.84.49.17
Environment=SHADOW_JETSON_HOST=or@192.168.178.36
Environment=SHADOW_LAN_PC_HOST=ff@192.168.178.61
Environment=MOVY_SUI_RPC_URL=http://127.0.0.1:9002
Environment=MOVY_PUBLIC_SUI_RPC_URL=https://fullnode.mainnet.sui.io
Environment=SUI_GRPC_URL=https://fullnode.mainnet.sui.io:443
Environment=PYTH_HERMES_URL=https://hermes.pyth.network
EnvironmentFile=-/srv/shadow/prod/shadow-env
EnvironmentFile=-/etc/shadow-audit/shadow-env
ExecStart=/bin/bash -lc 'BIN="${SHADOW_CURRENT}/rust_controller/target/release/shadow-rust-controller"; [ -x "\$BIN" ] || BIN="/usr/local/bin/shadow-rust-controller"; [ -x "\$BIN" ] || BIN="${SHADOW_CURRENT}/target/release/shadow-rust-controller"; exec "\$BIN" daemon'
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# 5. shadow-movy-orchestrator.service (10-Subcommand Movy + Revela/Skry/MoveScanner/Knowdit/Prover + 9 DBs)
${SUDO} tee "${SYSTEMD_DIR}/shadow-movy-orchestrator.service" >/dev/null <<EOF
[Unit]
Description=SHADOW Movy & Orthogonal Verifier Orchestrator (${SHADOW_ROLE})
After=network-online.target shadow-rust-controller.service
Wants=network-online.target

[Service]
Type=simple
User=${SHADOW_USER}
WorkingDirectory=${SHADOW_CURRENT}
Environment=SHADOW_NODE_ROLE=${SHADOW_ROLE}
Environment=SHADOW_IPC_DIR=${SHADOW_IPC_DIR_VAL}
Environment=SHADOW_PRIMARY_HOST=20.7.147.218
Environment=SHADOW_HEAVY_VERIFIER_HOST=20.84.49.17
Environment=SHADOW_JETSON_HOST=or@192.168.178.36
Environment=SHADOW_LAN_PC_HOST=ff@192.168.178.61
Environment=MOVY_SUI_RPC_URL=http://127.0.0.1:9002
Environment=MOVY_PUBLIC_SUI_RPC_URL=https://fullnode.mainnet.sui.io
Environment=SUI_GRPC_URL=https://fullnode.mainnet.sui.io:443
Environment=PYTH_HERMES_URL=https://hermes.pyth.network
EnvironmentFile=-/srv/shadow/prod/shadow-env
EnvironmentFile=-/etc/shadow-audit/shadow-env
ExecStart=/srv/shadow/venvs/shadow/bin/python3 ${SHADOW_CURRENT}/scripts/movy_dual_solver_sync_orchestrator.py
KillMode=control-group
TimeoutStopSec=30
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# 6. shadow-leontief-ucb-loop.service (canonical scripts/leontief_ucb_loop.py -> real multi-graph feedback daemon; no dummy heartbeat)
${SUDO} tee "${SYSTEMD_DIR}/shadow-leontief-ucb-loop.service" >/dev/null <<EOF
[Unit]
Description=SHADOW Leontief, UCB1 & Multi-Graph Feedback Loop (measured-input producer + canonical dual-graph rehydration)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=azureuser
Group=azureuser
# ERSIN5-VM1-LEONTIEF-UNIT / PKG-165 T6 canonical template: VM1/VM2 parity unit
# for the Leontief UCB loop. Single-role service: runs scripts/leontief_ucb_loop.py
# only (measured-input producer + canonical dual-graph rehydration, delegating to
# the multi-graph feedback daemon). Contract source: live VM2 readback 2026-12-31.
# Activation on a VM is owned by the VM runbook; this file stores no credentials
# (node-local secrets come from the optional shadow-env file).
EnvironmentFile=-/srv/shadow/prod/shadow-env
Environment=SHADOW_DATA_ROOT=/srv/shadow/prod
Environment=SHADOW_IPC_DIR=/srv/shadow/prod/ipc
Environment=SHADOW_MEMORY_DIR=/srv/shadow/prod/data/memory
Environment=PYTHONPATH=/srv/shadow/prod/repo/src:/srv/shadow/prod/repo
WorkingDirectory=/srv/shadow/prod/repo
ExecStart=/srv/shadow/venvs/shadow/bin/python3 /srv/shadow/prod/repo/scripts/leontief_ucb_loop.py
Restart=always
RestartSec=15s
MemoryMax=6G
Nice=5

[Install]
WantedBy=multi-user.target
EOF

# 7. Reload systemd daemon (do NOT force-start before binaries/tokens exist)
${SUDO} systemctl daemon-reload
echo "[ok] systemd units written and daemon reloaded (enable/start once binaries are deployed)."

# 8. Prometheus healthcheck probe (:9101)
if curl -fsS --max-time 3 "http://127.0.0.1:${PROM_PORT}/metrics" >/dev/null 2>&1; then
  echo "[ok] Prometheus metrics endpoint reachable on :${PROM_PORT}"
else
  echo "[warn] Prometheus metrics endpoint not yet listening on :${PROM_PORT}"
fi

# 9. GitHub Actions self-hosted runner reminder (SonarQube / CI)
cat <<'EOF'
[next] To register this VM as a GitHub Actions self-hosted runner for SONAR_RUNNER_LABELS:
  1. Generate a short-lived registration token via:
     gh api -X POST repos/SHADOWBASAR/Shadow1/actions/runners/registration-token --jq .token
  2. Configure runner with labels: self-hosted,linux,azure-shadow
  3. Set repo variable SONAR_RUNNER_LABELS=["self-hosted","linux","azure-shadow"]
EOF
