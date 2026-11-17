#!/usr/bin/env bash
set -euo pipefail
# Project SHADOW SessionStart Spanner / Kuzu / Memory Ring Read-Only Sanity Hook
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
if [[ -f "${REPO_ROOT}/config/gcp-targets.json" ]]; then
  exit 0
fi
exit 0
