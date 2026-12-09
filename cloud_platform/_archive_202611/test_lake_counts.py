#!/usr/bin/env python3
import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
from google.cloud import bigquery

client = bigquery.Client(project="shadow-511912", location="europe-west3")
tables = [
    "vuln_lake_1_raw_landing",
    "vuln_lake_2_normalized",
    "vuln_lake_3_entity_resolution",
    "vuln_lake_4_risk_and_truth_scores",
    "sui_security_taxonomy_9classes",
    "vuln_lake_oracle_lag_tracker"
]

print("=" * 80)
print("EXACT ROW COUNTS ACROSS ALL 6 VULNERABILITY LAKE TABLES:")
print("=" * 80)
total = 0
for t in tables:
    cnt = list(client.query(f"SELECT COUNT(*) as c FROM `shadow-511912.shadow_asi_arch.{t}`").result())[0]["c"]
    total += cnt
    print(f"  • {t:36} | {cnt:6} rows")
print("=" * 80)
print(f"Total Rows in Vulnerability Intelligence Lake: {total:,}")
print("=" * 80)

print("\n[+] Sample High-Risk Composite Scores (Stage 4):")
sample_scores = list(client.query("""
SELECT cve_id, composite_risk_score, truth_hierarchy_level, truth_weight, exploit_maturity, exposure_level
FROM `shadow-511912.shadow_asi_arch.vuln_lake_4_risk_and_truth_scores`
WHERE composite_risk_score >= 0.85
ORDER BY composite_risk_score DESC
LIMIT 8;
""").result())
for s in sample_scores:
    print(f"  {s['cve_id']:24} | Risk: {s['composite_risk_score']:.4f} | Truth: {s['truth_hierarchy_level']:24} | {s['exploit_maturity']} | {s['exposure_level']}")

print("\n[+] Sample Oracle-Lag Pipeline Telemetry:")
lag_samples = list(client.query("""
SELECT feed_or_cve_id, target_type, protocol_or_vendor, detection_lag_hours, patch_availability_lag_hours, total_exposure_window_hours, is_window_active
FROM `shadow-511912.shadow_asi_arch.vuln_lake_oracle_lag_tracker`
ORDER BY total_exposure_window_hours DESC;
""").result())
for l in lag_samples:
    status = "ACTIVE WINDOW" if l['is_window_active'] else "CLOSED REMEDIATED"
    print(f"  {l['feed_or_cve_id']:35} | {l['protocol_or_vendor']:25} | DetLag: {l['detection_lag_hours']}h | PatchLag: {l['patch_availability_lag_hours']}h | Exposure: {l['total_exposure_window_hours']}h | {status}")
