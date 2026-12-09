#!/usr/bin/env bash
set -e

echo "=== 1. BIGQUERY FUNNEL COUNTS ==="
echo "autonomous_bqai_discovery_findings:"
bq query --project_id=shadow-511912 --use_legacy_sql=false "SELECT count(*) as total_unfiltered_candidates FROM \`shadow-511912.shadow_asi_arch.autonomous_bqai_discovery_findings\`"

echo "function_defect_eval_space:"
bq query --project_id=shadow-511912 --use_legacy_sql=false "SELECT count(*) as total_eval_space FROM \`shadow-511912.shadow_asi_arch.function_defect_eval_space\`"

echo "verified_invariants:"
bq query --project_id=shadow-511912 --use_legacy_sql=false "SELECT count(*) as total_verified_invariants FROM \`shadow-511912.shadow_asi_arch.verified_invariants\`"

echo "verified_invariants sample:"
bq query --project_id=shadow-511912 --use_legacy_sql=false --format=prettyjson "SELECT * FROM \`shadow-511912.shadow_asi_arch.verified_invariants\` LIMIT 5"
