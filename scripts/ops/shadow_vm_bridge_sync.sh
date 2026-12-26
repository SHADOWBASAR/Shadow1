#!/usr/bin/env bash
# PKG-155: thin, fail-closed wrapper for the Python cross-node bridge.
# Protected legacy artifacts remain excluded from blind synchronization:
# --exclude=shadow_ipc_bus.sqlite3 --exclude=shadow_ipc_bus.sqlite3-wal
# --exclude=shadow_ipc_bus.sqlite3-shm --exclude=kuzu_l2_w1_w10.arrow
# --exclude=static_kuzu_facts.jsonl (peer copy: static_kuzu_facts.vm2.jsonl).
# The Python implementation uses sqlite3.Connection.backup and explicit
# INSERT OR IGNORE INTO main.ipc_validation_queue / ipc_smt_witnesses merges.
set -euo pipefail
exec 9>/tmp/shadow-vm-bridge-sync.lock
if ! flock -n 9; then
  echo 'shadow VM bridge sync is already running' >&2
  exit 0
fi
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${SHADOW_PYTHON_BIN:-python3}"
if [[ -x /srv/shadow/venvs/shadow/bin/python3 && -z "${SHADOW_PYTHON_BIN:-}" ]]; then
  PYTHON_BIN=/srv/shadow/venvs/shadow/bin/python3
fi
exec "$PYTHON_BIN" "$SCRIPT_DIR/shadow_cross_node_bridge_sync.py" "$@"
