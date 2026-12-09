import sqlite3
import json

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
c = conn.cursor()

# Get all DOM findings
c.execute("""
    SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, bounty_estimate_usd, blake3_digest, gate_status, checkpoint, updated_at
    FROM verified_findings_v4
    WHERE finding_id LIKE 'DOM%'
""")
dom_rows = c.fetchall()

# Also get calibration pairs
c.execute("SELECT calibration_id, protocol_name, pattern_code, template_id, title, historical_loss_usd FROM calibration_pairs")
calib_pairs = c.fetchall()

# Domain patterns
c.execute("SELECT pattern_code, category, title, entry_protocol, module_name, function_name, formal_invariant FROM domain_patterns")
domain_patterns = {r[0]: r[1:] for r in c.fetchall()}

print(f"Total DOM rows: {len(dom_rows)}")

# Known calibration IDs / pattern codes
calib_codes = {}
for cp in calib_pairs:
    cid, proto, code, tmpl, title, loss = cp
    if code:
        calib_codes[code.strip()] = (cid, proto, title, loss)

# Analyze and group DOM rows
canonical_map = {}
calib_filtered = []
rule8_filtered = []
rule9_filtered = []

for r in dom_rows:
    fid, proto, target, defect, sev, tvl, bounty, digest, gate, cp, updated = r
    
    # Check if this matches a calibration benchmark
    is_calib = False
    calib_info = None
    
    # Direct code match
    for code, info in calib_codes.items():
        if code.lower() in fid.lower():
            is_calib = True
            calib_info = info
            break
            
    # Content check for known patched vulnerabilities
    if not is_calib:
        if "shlw" in fid.lower() or "shlw" in target.lower():
            is_calib = True
            calib_info = ("CALIB-01", "Cetus", "Cetus CLMM $223M checked_shlw Bitmask Inversion Overflow (Patched 2025-05-22)", 223000000.0)
        elif "sui-bridge-nonce" in fid.lower() or ("bridge" in proto.lower() and "nonce" in target.lower()):
            is_calib = True
            calib_info = ("CALIB-04", "Sui_Bridge", "Sui Native Bridge Epoch Boundary Nonce Replay (Patched)", 0.0)
        elif "typus" in fid.lower() and "oracle" in fid.lower():
            is_calib = True
            calib_info = ("CALIB-02", "Typus", "Typus Finance $3.44M Unasserted Boolean in update_v2 (Patched)", 3440000.0)
        elif "zellic" in fid.lower():
            is_calib = True
            calib_info = ("CALIB-10", "Sui_Core", "Zellic CVE-2023-Billion-Dollar CFG Dead-Loop (Patched)", 0.0)
            
    if is_calib:
        calib_filtered.append({
            "finding_id": fid,
            "calibration_id": calib_info[0],
            "protocol": calib_info[1],
            "title": calib_info[2],
            "historical_loss_usd": calib_info[3],
            "affected_target": target,
            "defect_class": defect,
            "status": "HISTORICAL_PATCHED_BENCHMARK"
        })
        continue

    # Rule 8 check: balance::join linter FP
    if "balance::join" in target.lower() or "balance_join" in fid.lower() or "coin::into_balance" in target.lower():
        rule8_filtered.append({
            "finding_id": fid,
            "protocol": proto,
            "affected_target": target,
            "defect_class": defect,
            "reason": "RULE_8_BALANCE_JOIN_LINTER_FALSE_POSITIVE"
        })
        continue

    # Rule 9 check: static markdown catalog from docs/20 without execution witness
    if "none" in proto.lower() or "n/a" in target.lower() or "unknown" in target.lower() or target.strip() == "":
        rule9_filtered.append({
            "finding_id": fid,
            "protocol": proto,
            "affected_target": target,
            "defect_class": defect,
            "reason": "RULE_9_MARKDOWN20_STATIC_CATALOG_NO_WITNESS"
        })
        continue

    # Clean target string into canonical key: protocol::module::function::defect_class
    clean_target = target.split('#')[0].strip()
    canon_key = f"{proto.strip().lower()}::{clean_target.lower()}::{defect.strip().upper()}"
    
    if canon_key not in canonical_map:
        canonical_map[canon_key] = []
    canonical_map[canon_key].append(r)

print(f"Calibration filtered: {len(calib_filtered)}")
print(f"Rule 8 filtered: {len(rule8_filtered)}")
print(f"Rule 9 filtered: {len(rule9_filtered)}")
print(f"Canonical genuine unfixed target clusters: {len(canonical_map)}")

total_dom_unfixed_rows = sum(len(v) for v in canonical_map.values())
print(f"Total rows in genuine unfixed clusters: {total_dom_unfixed_rows}")

conn.close()
