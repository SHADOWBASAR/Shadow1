#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR="/mnt/disks/shadow-data/backups/hot_backup_20261118_213926"
REPO="/mnt/disks/shadow-data/Shadow1"

echo "=== RESTORING PROJECT SHADOW HOT STATE FROM ${BACKUP_DIR} ==="
echo "1. Restoring /dev/shm volatile RAM states..."
sudo -u User mkdir -p /dev/shm/shadow_ipc /dev/shm/shadow /dev/shm/movy_builds
sudo -u User rsync -a "${BACKUP_DIR}/layer1_dev_shm/" /dev/shm/

echo "2. Verifying /usr/local/bin/movy and /usr/local/bin/shadow-rust-controller..."
sudo install -o User -g User -m 0755 "${BACKUP_DIR}/layer5_binaries_and_code/bin__movy" /usr/local/bin/movy
sudo install -o root -g root -m 0755 "${BACKUP_DIR}/layer5_binaries_and_code/bin__shadow-rust-controller" /usr/local/bin/shadow-rust-controller

echo "3. Ensuring clean .move/git locks & Kuzu WAL health..."
find /home/User/.move/git -name "*.lock" -delete 2>/dev/null || true
sudo -u User "${REPO}/.venv/bin/python" -c "from edge_memory.kuzu_cpg_engine import quarantine_torn_kuzu_wal_if_sigsegv; print(quarantine_torn_kuzu_wal_if_sigsegv('/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db'))"

echo "4. Starting services..."
sudo systemctl daemon-reload
sudo systemctl restart sui-fork-339738000.service sui-fork-341905794.service
sudo systemctl restart shadow-movy-engine.service shadow-rust-controller.service shadow-movy-orchestrator.service shadow-prometheus-exporter.service openclaw-gateway.service
echo "=== RESTORE COMPLETE ==="
