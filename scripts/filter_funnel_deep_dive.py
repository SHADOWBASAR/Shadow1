import sqlite3
import json
from collections import defaultdict

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
cursor = conn.cursor()

# Get calibration pairs info
cursor.execute("SELECT calibration_id, protocol_name, pattern_code, template_id, title, patched_package_digest, historical_loss_usd FROM calibration_pairs")
calib_rows = cursor.fetchall()
calib_finding_ids = {r[2] for r in calib_rows}
calib_protocols = {r[1] for r in calib_rows}

print(f"Loaded {len(calib_rows)} calibration pairs:")
for cr in calib_rows:
    print(f"  {cr[0]}: {cr[1]} - {cr[2]} ({cr[4]}) - patched_digest: {cr[5]}")

cursor.execute("SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, bounty_estimate_usd, blake3_digest, gate_status, checkpoint, updated_at FROM verified_findings_v4")
findings = cursor.fetchall()

# Classify findings
funnel = {
    "total_raw_rows": len(findings),
    "by_prefix": defaultdict(int),
    "deduplicated_by_function_defect": defaultdict(list),
    "historical_calibration_benchmarks": [],
    "rule8_linter_fp_balance_join": [],
    "rule9_markdown20_static_catalog": [],
    "gate_c_rejected_low_extraction": [],
    "gate_b_insufficient_confidence": [],
    "unique_unfixed_verified_production": []
}

# Group by canonical function key: (protocol.lower(), affected_target.lower(), defect_class.upper())
by_target_key = defaultdict(list)

for f in findings:
    fid, proto, target, defect, sev, tvl, bounty, b3, gate, cp, upd = f
    prefix = fid.split('-')[0]
    funnel["by_prefix"][prefix] += 1
    
    # Canonical key
    key = (proto.strip().lower(), target.strip().lower(), defect.strip().upper())
    by_target_key[key].append(f)

print(f"\nUnique target keys across 3185 rows: {len(by_target_key)}")

# Now classify unique canonical keys (deduplication)
for key, row_group in by_target_key.items():
    primary = row_group[0]
    fid, proto, target, defect, sev, tvl, bounty, b3, gate, cp, upd = primary
    
    # Check 1: Historical Calibration Benchmark (Cetus checked_shlw patched, Typus update_v2, Nemo, Sui Bridge, etc.)
    is_calib = False
    for cr in calib_rows:
        if fid == cr[2] or cr[2] in fid or (cr[1].lower() in proto and cr[3] in defect):
            is_calib = True
            funnel["historical_calibration_benchmarks"].append({
                "key": key,
                "primary_id": fid,
                "calibration_pair": cr[0],
                "description": cr[4],
                "rows_in_group": len(row_group)
            })
            break
    if is_calib:
        continue
        
    # Check 2: Rule 8 - balance::join or unused constant / lint FP
    # Move idioms: balance::join discarded return value, unused constant, etc.
    if "balance" in target and ("join" in target or "split" in target or "withdraw" in target) and defect in ["D2", "C3"]:
        funnel["rule8_linter_fp_balance_join"].append({
            "key": key,
            "primary_id": fid,
            "target": target,
            "defect": defect,
            "rows_in_group": len(row_group),
            "reason": "Discarded return value of balance::join / standard linear resource idiom"
        })
        continue

    # Check 3: Rule 9 - Markdown-20 Static Catalog Row without dynamic witness
    # e.g. "docs/20", "Tool: None/Belobog", "Module: N/A", or static catalog placeholders
    if "docs/20" in target or "n/a" in target or "unknown" in target or fid.startswith("POC-") and len(row_group) == 1 and bounty == 0:
        funnel["rule9_markdown20_static_catalog"].append({
            "key": key,
            "primary_id": fid,
            "target": target,
            "defect": defect,
            "rows_in_group": len(row_group),
            "reason": "Static catalog / documentation placeholder without execution witness"
        })
        continue

    # Check 4: Gate C - Net Extraction <= $100
    # If bounty/extraction == 0 or marked with 0 extraction in execution
    if tvl == 0 and bounty == 0:
        funnel["gate_c_rejected_low_extraction"].append({
            "key": key,
            "primary_id": fid,
            "target": target,
            "defect": defect,
            "rows_in_group": len(row_group),
            "reason": "Net extraction $0.00 <= $100.0 threshold"
        })
        continue

    # Check 5: Gate B - Bayesian confidence < 93.4615%
    # e.g. Single tool unconfirmed
    if gate == "UNVERIFIED_CANDIDATE" or gate == "REJECTED":
        funnel["gate_b_insufficient_confidence"].append({
            "key": key,
            "primary_id": fid,
            "target": target,
            "defect": defect,
            "rows_in_group": len(row_group),
            "reason": "Confidence < 93.4615% or unconfirmed single witness"
        })
        continue

    # Otherwise: Genuine Unfixed Verified Production Finding
    funnel["unique_unfixed_verified_production"].append({
        "key": f"{proto}::{target}::{defect}",
        "primary_id": fid,
        "protocol": proto,
        "affected_target": target,
        "defect_class": defect,
        "severity": sev,
        "tvl_risk_usd": tvl,
        "bounty_estimate_usd": bounty,
        "blake3_digest": b3,
        "gate_status": gate,
        "checkpoint": cp,
        "instances_collapsed": len(row_group),
        "related_ids": [r[0] for r in row_group[:5]]
    })

print("\n=== FILTER FUNNEL SUMMARY ===")
print(f"Total raw rows in verified_findings_v4: {funnel['total_raw_rows']}")
print(f"By prefix: {dict(funnel['by_prefix'])}")
print(f"Total unique (protocol, target, defect) keys: {len(by_target_key)}")
print(f"1. Historical Calibration Benchmarks (Cetus checked_shlw patched, etc.): {len(funnel['historical_calibration_benchmarks'])}")
print(f"2. Rule 8 Linter FPs (balance::join, unused const): {len(funnel['rule8_linter_fp_balance_join'])}")
print(f"3. Rule 9 Static Catalog (docs/20 without witness): {len(funnel['rule9_markdown20_static_catalog'])}")
print(f"4. Gate C Low Extraction (<=$100): {len(funnel['gate_c_rejected_low_extraction'])}")
print(f"5. Gate B Low Confidence (<93.4615%): {len(funnel['gate_b_insufficient_confidence'])}")
print(f"--> UNIQUE UNFIXED VERIFIED PRODUCTION FINDINGS: {len(funnel['unique_unfixed_verified_production'])}")

print("\nSample unique unfixed verified findings:")
for uv in funnel["unique_unfixed_verified_production"][:10]:
    print(f"  {uv['primary_id']} | {uv['protocol']} | {uv['affected_target']} | {uv['defect_class']} | {uv['severity']} | Risk: ${uv['tvl_risk_usd']:,.0f} | Collapsed: {uv['instances_collapsed']} runs")
