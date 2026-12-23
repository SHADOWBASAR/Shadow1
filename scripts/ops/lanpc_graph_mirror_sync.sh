#!/usr/bin/env bash
# SHADOW v26.0 / PKG-132: Bidirectional graph & memory mirror sync for LAN-PC (ff@192.168.178.41).
# Mirrors VM1 (20.91.202.61) and VM2 (20.83.33.78, shadow-vm2-replacement, centralus) prod memory/IPC artifacts into
# /home/ff/shadow1_mirror/{vm1,vm2}/ and records a non-destructive MERGE summary node
# in the local Neo4j project-graph container (if running and credentials are present). VM2 history (PKG-146, 2026-12-23): former heavy verifier gcp-spot-recovery (48.217.232.252, eastus) was unreachable and replaced by shadow-vm2-replacement (20.83.33.78, centralus); historical records preserved.

set -euo pipefail

LOCK_FILE="/tmp/shadow_lanpc_sync.lock"
exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[lanpc-sync] another sync instance is already running; skipping."
  exit 0
fi

MIRROR_ROOT="${SHADOW_MIRROR_ROOT:-/home/ff/shadow1_mirror}"
VM1_HOST="${SHADOW_VM1_HOST:-azureuser@20.91.202.61}"
VM2_HOST="${SHADOW_VM2_HOST:-azureuser@20.83.33.78}"
SSH_OPTS="-o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=2"
RSYNC_SSH="ssh ${SSH_OPTS}"
NEO4J_CONTAINER="${SHADOW_NEO4J_CONTAINER:-global-openclaw-memory-project-graph-1}"

MEMORY_FILES=(
  "verified_findings_ledger.jsonl"
  "leontief_atlas_priors.json"
  "dual_graph_state.json"
  "asi_arch_memory.db"
  "helix_graph_vector.sqlite3"
  "graphnosis.gai"
  "move_rules.metta"
)

IPC_FILES=(
  "static_decompile_status.json"
)

sync_vm() {
  local label="$1"
  local host="$2"
  local dest="${MIRROR_ROOT}/${label}"
  mkdir -p "${dest}"

  echo "[lanpc-sync] syncing ${label} (${host}) -> ${dest}"
  for f in "${MEMORY_FILES[@]}"; do
    rsync -az --timeout=25 -e "${RSYNC_SSH}" "${host}:/srv/shadow/prod/data/memory/${f}" "${dest}/${f}" 2>/dev/null || \
      echo "[lanpc-sync] warn: ${label} missing /srv/shadow/prod/data/memory/${f}"
  done
  for f in "${IPC_FILES[@]}"; do
    rsync -az --timeout=25 -e "${RSYNC_SSH}" "${host}:/srv/shadow/prod/ipc/${f}" "${dest}/${f}" 2>/dev/null || \
      echo "[lanpc-sync] info: ${label} optional /srv/shadow/prod/ipc/${f} not present"
  done
}

sync_vm "vm1" "${VM1_HOST}"
sync_vm "vm2" "${VM2_HOST}"

SYNC_TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
VM1_COUNT="$(find "${MIRROR_ROOT}/vm1" -maxdepth 1 -type f | wc -l)"
VM2_COUNT="$(find "${MIRROR_ROOT}/vm2" -maxdepth 1 -type f | wc -l)"

# Non-destructive MERGE into local Neo4j container using its own runtime env (never printed).
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx "${NEO4J_CONTAINER}"; then
  docker exec \
    -e SYNC_TS="${SYNC_TS}" \
    -e VM1_COUNT="${VM1_COUNT}" \
    -e VM2_COUNT="${VM2_COUNT}" \
    "${NEO4J_CONTAINER}" sh -c '
      if [ -n "${NEO4J_AUTH:-}" ] && echo "${NEO4J_AUTH}" | grep -q "/"; then
        NUSER="${NEO4J_AUTH%%/*}"
        NPASS="${NEO4J_AUTH#*/}"
        cypher-shell -u "${NUSER}" -p "${NPASS}" \
          "MERGE (s:ShadowMirrorSync {id: \"lanpc-pkg132\"}) SET s.last_sync_utc = \"${SYNC_TS}\", s.vm1_files = toInteger(${VM1_COUNT}), s.vm2_files = toInteger(${VM2_COUNT}), s.source_vm1 = \"20.91.202.61\", s.source_vm2 = \"20.83.33.78\";" \
          >/dev/null 2>&1 && echo "[lanpc-sync] neo4j MERGE ok" || echo "[lanpc-sync] warn: neo4j MERGE skipped/failed"
      else
        echo "[lanpc-sync] info: NEO4J_AUTH not set in container; skipping MERGE"
      fi
    ' || echo "[lanpc-sync] warn: docker exec neo4j failed"
else
  echo "[lanpc-sync] info: neo4j container ${NEO4J_CONTAINER} not running; skipping MERGE"
fi

echo "[lanpc-sync] done at ${SYNC_TS} (vm1_files=${VM1_COUNT}, vm2_files=${VM2_COUNT})"
