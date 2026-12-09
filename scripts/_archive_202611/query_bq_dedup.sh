#!/usr/bin/env bash
set -e

echo "=== 2. DEDUPLICATION METRICS IN BIGQUERY ==="
echo "Distinct job_id in verified_invariants:"
bq query --project_id=shadow-511912 --use_legacy_sql=false "SELECT count(DISTINCT job_id) as distinct_jobs FROM \`shadow-511912.shadow_asi_arch.verified_invariants\`"

echo "Distinct (target_protocol, target_module, property_id) in verified_invariants:"
bq query --project_id=shadow-511912 --use_legacy_sql=false "SELECT count(DISTINCT CONCAT(target_protocol, '::', target_module, '::', property_id)) as distinct_properties FROM \`shadow-511912.shadow_asi_arch.verified_invariants\`"

echo "All distinct job_ids in verified_invariants:"
bq query --project_id=shadow-511912 --use_legacy_sql=false --max_rows=50 "SELECT job_id, target_protocol, target_module, property_id, count(*) as runs FROM \`shadow-511912.shadow_asi_arch.verified_invariants\` GROUP BY job_id, target_protocol, target_module, property_id ORDER BY runs DESC"
