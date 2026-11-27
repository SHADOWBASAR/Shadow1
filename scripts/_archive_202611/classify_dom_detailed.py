import sqlite3
import json

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
c = conn.cursor()

# Get all DOM findings
c.execute("SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, bounty_estimate_usd, blake3_digest, gate_status, checkpoint FROM verified_findings_v4 WHERE finding_id LIKE 'DOM%'")
dom_findings = c.fetchall()

# Also get all domain_patterns
c.execute("SELECT pattern_code, category, title, entry_protocol, module_name, function_name, formal_invariant FROM domain_patterns")
domain_patterns = {r[0]: r[1:] for r in c.fetchall()}

# Calibration pairs
c.execute("SELECT calibration_id, protocol_name, pattern_code, template_id, title, historical_loss_usd FROM calibration_pairs")
calib_pairs = c.fetchall()

print(f"Total DOM findings: {len(dom_findings)}")
print(f"Total calibration pairs: {len(calib_pairs)}")
print(f"Total domain patterns: {len(domain_patterns)}")

# Inspect calibration pairs
print("\n--- Calibration Pairs ---")
calib_codes = set()
for cp in calib_pairs:
    print(f"  {cp[0]}: {cp[1]} | Code: {cp[2]} | {cp[4]} | Loss: ${cp[5]:,.0f}")
    if cp[2]:
        calib_codes.add(cp[2].strip())

# Analyze each DOM finding
dom_analysis = []
calib_matches = []
rule8_matches = []
rule9_matches = []
unfixed_candidates = []

for f in dom_findings:
    fid, proto, target, defect, sev, tvl, bounty, digest, gate, cp = f
    
    # Check if matches calibration pair by pattern_code or title/name
    is_calib = False
    matched_calib = None
    
    # Check if pattern_code in fid or target
    for c_id, c_proto, c_code, c_tmpl, c_title, c_loss in calib_pairs:
        if c_code and c_code.lower() in fid.lower():
            is_calib = True
            matched_calib = c_id
            break
        # Also check protocol + keyword
        if "cetus" in c_proto.lower() and "shlw" in fid.lower():
            is_calib = True
            matched_calib = c_id
            break
        if "sui_bridge" in c_proto.lower() and "bridge" in fid.lower() and "nonce" in fid.lower():
            is_calib = True
            matched_calib = c_id
            break
        if "typus" in c_proto.lower() and "typus" in fid.lower():
            is_calib = True
            matched_calib = c_id
            break
        if "zellic" in fid.lower():
            is_calib = True
            matched_calib = c_id
            break

    # Rule 8 check: balance::join linter FP
    is_rule8 = "balance::join" in target.lower() or "balance_join" in fid.lower() or "coin::into_balance" in target.lower()

    # Rule 9 check: static markdown catalog from docs/20 without execution witness
    is_rule9 = "none" in proto.lower() or "n/a" in target.lower() or "unknown" in target.lower()

    item = {
        "finding_id": fid,
        "protocol": proto,
        "affected_target": target,
        "defect_class": defect,
        "severity": sev,
        "tvl_risk_usd": tvl,
        "bounty_estimate_usd": bounty,
        "gate_status": gate,
        "checkpoint": cp,
        "is_calib": is_calib,
        "calib_id": matched_calib,
        "is_rule8": is_rule8,
        "is_rule9": is_rule9
    }
    dom_analysis.append(item)
    if is_calib:
        calib_matches.append(item)
    elif is_rule8:
        rule8_matches.append(item)
    elif is_rule9:
        rule9_matches.append(item)
    else:
        unfixed_candidates.append(item)

print(f"\n--- DOM Classification Breakdown ---")
print(f"Total DOM findings: {len(dom_analysis)}")
print(f"  Historical Calibration Benchmarks (Patched): {len(calib_matches)}")
for cm in calib_matches:
    print(f"    - {cm['finding_id']} -> {cm['calib_id']} ({cm['protocol']})")

print(f"  Rule 8 (balance::join Linter FPs): {len(rule8_matches)}")
for r8 in rule8_matches:
    print(f"    - {r8['finding_id']} ({r8['affected_target']})")

print(f"  Rule 9 (Static Catalog docs/20): {len(rule9_matches)}")
for r9 in rule9_matches:
    print(f"    - {r9['finding_id']} ({r9['affected_target']})")

print(f"  Genuine Unfixed Production Candidates: {len(unfixed_candidates)}")
print("\nSample of Genuine Unfixed Candidates (first 10):")
for u in unfixed_candidates[:10]:
    print(f"    - {u['finding_id']} | {u['protocol']} | {u['affected_target']} | {u['defect_class']} | {u['severity']} | TVL: ${u['tvl_risk_usd']:,.0f}")

conn.close()
