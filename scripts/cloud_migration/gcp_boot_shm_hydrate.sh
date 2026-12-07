#!/usr/bin/env bash
# scripts/cloud_migration/gcp_boot_shm_hydrate.sh
#
# PKG-84: Boot-resilient /dev/shm hydration for GCP Spot VM (shadow-spot-control).
#
# Guarantees (AGENTS.md F-27 / F-28):
# - Atomic staging via temporary file + `mv -f` (no partial reads by Rust/Python).
# - Idempotent: skips rewriting when destination already matches source byte-for-byte.
# - NEVER deletes Kuzu lock files or `.wal` files.
# - Single-writer safe: only invokes sync_unified_multi_graph.py when
#   shadow-movy-orchestrator.service is not active.

set -euo pipefail

SHADOW_PERSIST_ROOT="${SHADOW_PERSIST_ROOT:-/srv/shadow/prod}"
SHADOW_SHM_SNAPSHOT_DIR="${SHADOW_SHM_SNAPSHOT_DIR:-/dev/shm/shadow/hydrated_master_snapshot}"
SHADOW_IPC_DIR="${SHADOW_IPC_DIR:-/dev/shm/shadow_ipc}"
SHADOW_PERSIST_SNAPSHOT_DIR="${SHADOW_PERSIST_SNAPSHOT_DIR:-${SHADOW_PERSIST_ROOT}/hydrated_master_snapshot}"
SHADOW_FALLBACK_SNAPSHOT_DIR="${SHADOW_FALLBACK_SNAPSHOT_DIR:-${SHADOW_PERSIST_ROOT}/movy_runs/deepbook/output_latest}"
SHADOW_PERSIST_MEMORY_DIR="${SHADOW_PERSIST_MEMORY_DIR:-${SHADOW_PERSIST_ROOT}/data/memory}"
SHADOW_REPO_DIR="${SHADOW_REPO_DIR:-/opt/shadow/current}"
SHADOW_PYTHON_BIN="${SHADOW_PYTHON_BIN:-${SHADOW_REPO_DIR}/.venv/bin/python}"
SHADOW_SYNC_SCRIPT="${SHADOW_SYNC_SCRIPT:-${SHADOW_REPO_DIR}/edge_memory/sync_unified_multi_graph.py}"
SHADOW_OWNER_USER="${SHADOW_OWNER_USER:-ersin_basar_web_de}"
SHADOW_OWNER_GROUP="${SHADOW_OWNER_GROUP:-ersin_basar_web_de}"

apply_owner() {
    local target="$1"
    if [ "$(id -u)" -eq 0 ] && id "${SHADOW_OWNER_USER}" >/dev/null 2>&1; then
        chown "${SHADOW_OWNER_USER}:${SHADOW_OWNER_GROUP}" "${target}" || true
    fi
}

ensure_dir() {
    local dir="$1"
    if [ ! -d "${dir}" ]; then
        mkdir -p "${dir}"
    fi
    apply_owner "${dir}"
}

atomic_stage_file() {
    local src="$1"
    local dst="$2"

    if [ ! -s "${src}" ]; then
        return 1
    fi

    ensure_dir "$(dirname "${dst}")"

    if [ -s "${dst}" ] && cmp -s "${src}" "${dst}"; then
        apply_owner "${dst}"
        return 0
    fi

    local tmp="${dst}.tmp.$$"
    if ! cp -p "${src}" "${tmp}"; then
        rm -f "${tmp}"
        return 1
    fi
    chmod 0644 "${tmp}" || true
    apply_owner "${tmp}"
    mv -f "${tmp}" "${dst}"
    return 0
}

orchestrator_is_active() {
    if command -v systemctl >/dev/null 2>&1; then
        if systemctl is-active --quiet shadow-movy-orchestrator.service 2>/dev/null; then
            return 0
        fi
    fi
    return 1
}

main() {
    ensure_dir "$(dirname "${SHADOW_SHM_SNAPSHOT_DIR}")"
    ensure_dir "${SHADOW_SHM_SNAPSHOT_DIR}"
    ensure_dir "${SHADOW_PERSIST_SNAPSHOT_DIR}"
    ensure_dir "${SHADOW_IPC_DIR}"

    # 1. Restore hydrated_master_snapshot/{env.bin,fuzz_meta.json}
    local snap_files=("env.bin" "fuzz_meta.json")
    for fname in "${snap_files[@]}"; do
        local persist_file="${SHADOW_PERSIST_SNAPSHOT_DIR}/${fname}"
        local fallback_file="${SHADOW_FALLBACK_SNAPSHOT_DIR}/${fname}"
        local shm_file="${SHADOW_SHM_SNAPSHOT_DIR}/${fname}"

        if [ ! -s "${persist_file}" ] && [ -s "${fallback_file}" ]; then
            atomic_stage_file "${fallback_file}" "${persist_file}"
        fi
        if [ -s "${persist_file}" ]; then
            atomic_stage_file "${persist_file}" "${shm_file}"
        fi
    done

    # 2. Stage /dev/shm/shadow_ipc/*.{arrow,json,sbf} from persistent memory dir
    local ipc_artifacts=(
        "kuzu_l2_w1_w10.arrow"
        "kuzu_l2_w1_w10_index.json"
        "kuzu_cpg_projection.arrow"
        "leontief_atlas_priors.arrow"
        "leontief_atlas_priors.sbf"
        "leontief_atlas_priors.json"
    )
    local missing_ipc=0
    for art in "${ipc_artifacts[@]}"; do
        local persist_art="${SHADOW_PERSIST_MEMORY_DIR}/${art}"
        local shm_art="${SHADOW_IPC_DIR}/${art}"
        if [ -s "${persist_art}" ]; then
            atomic_stage_file "${persist_art}" "${shm_art}"
        elif [ ! -s "${shm_art}" ]; then
            missing_ipc=1
        fi
    done

    # 3. Single-writer fallback via sync_unified_multi_graph.py ONLY if orchestrator is stopped
    if [ "${missing_ipc}" -eq 1 ] && [ -x "${SHADOW_PYTHON_BIN}" ] && [ -f "${SHADOW_SYNC_SCRIPT}" ]; then
        if ! orchestrator_is_active; then
            SHADOW_IPC_ROOT="${SHADOW_IPC_DIR}" "${SHADOW_PYTHON_BIN}" "${SHADOW_SYNC_SCRIPT}" \
                --memory-dir "${SHADOW_PERSIST_MEMORY_DIR}" >/dev/null 2>&1 || true
            for art in "${ipc_artifacts[@]}"; do
                local persist_art="${SHADOW_PERSIST_MEMORY_DIR}/${art}"
                local shm_art="${SHADOW_IPC_DIR}/${art}"
                if [ -s "${shm_art}" ] && [ ! -s "${persist_art}" ]; then
                    atomic_stage_file "${shm_art}" "${persist_art}" || true
                elif [ -s "${persist_art}" ] && [ ! -s "${shm_art}" ]; then
                    atomic_stage_file "${persist_art}" "${shm_art}" || true
                fi
            done
        fi
    fi
}

main "$@"
