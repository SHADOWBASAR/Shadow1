#!/usr/bin/env bash
# Start a sui-fork with first-seed inputs, or resume an existing fork without
# re-seeding. The upstream binary rejects non-empty seed inputs when a manifest
# exists; network/checkpoint validation remains enforced by the binary.
set -Eeuo pipefail

if [ "$#" -lt 4 ]; then
  printf 'Usage: %s NETWORK CHECKPOINT DATA_DIR RPC_ADDR [--object ID ...]\n' "$0" >&2
  exit 2
fi
NETWORK="$1"
CHECKPOINT="$2"
DATA_DIR="$3"
RPC_ADDR="$4"
shift 4
SEED_ARGS=("$@")
FORK_BIN="${SUI_FORK_BIN:-/usr/local/bin/sui-fork-real}"

if [ -f "${DATA_DIR}/seed_manifest.json" ]; then
  exec "${FORK_BIN}" start \
    --network "${NETWORK}" \
    --checkpoint "${CHECKPOINT}" \
    --data-dir "${DATA_DIR}" \
    --rpc-addr "${RPC_ADDR}"
fi

exec "${FORK_BIN}" start \
  --network "${NETWORK}" \
  --checkpoint "${CHECKPOINT}" \
  --data-dir "${DATA_DIR}" \
  --rpc-addr "${RPC_ADDR}" \
  "${SEED_ARGS[@]}"
