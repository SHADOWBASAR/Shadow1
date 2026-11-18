#!/usr/bin/env bash
set -euo pipefail
# Project SHADOW SessionStart Spanner / Kuzu / 5 Knowledge Stores Read-Only Sanity Hook
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${SHADOW_REPO_ROOT:-$(cd "${SCRIPT_DIR}/../.." && pwd)}"
if [[ ! -d "${REPO_ROOT}/data/knowledge_stores" && -d "/mnt/disks/shadow-data/Shadow1/data/knowledge_stores" ]]; then
  REPO_ROOT="/mnt/disks/shadow-data/Shadow1"
fi

if [[ -f "${REPO_ROOT}/config/gcp-targets.json" ]]; then
  for store in codewissen dokuwissen graphwissen laufzeitwissen verifikationswissen; do
    if [[ ! -f "${REPO_ROOT}/data/knowledge_stores/${store}/STORE_MANIFEST.json" ]]; then
      echo "[session_init] Notice: missing STORE_MANIFEST.json in ${store}" >&2
    fi
  done
  exit 0
fi
exit 0
