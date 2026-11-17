import sqlite3
import json

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
c = conn.cursor()

c.execute("""
    SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, bounty_estimate_usd, blake3_digest, gate_status, checkpoint, updated_at
    FROM verified_findings_v4
    WHERE finding_id LIKE 'DOM%'
""")
dom_rows = c.fetchall()

# Exclude calibration benchmarks:
calib_fids = {
    "DOM-CETUS-SHLW-WRAP-001",
    "DOM-SUI-BRIDGE-NONCE-050",
    "DOM-CROSS-TYPUS-SUILEND-058",
    "DOM-SHADOW-XPROT-INV-02-SHLW-TRUNCATION-116",
    "DOM-SHADOW-LIVE-INV-03-CETUS-SHLW-BITMASK-126"
}

unfixed_dom = [r for r in dom_rows if r[0] not in calib_fids]
print(f"Unfixed DOM rows: {len(unfixed_dom)}")

# Group by canonical target
clusters = {}
for r in unfixed_dom:
    fid, proto, target, defect, sev, tvl, bounty, digest, gate, cp, updated = r
    clean_target = target.split('#')[0].strip()
    key = (proto.strip(), clean_target, defect.strip())
    if key not in clusters:
        clusters[key] = []
    clusters[key].append(r)

print(f"Unique canonical clusters: {len(clusters)}")

sorted_clusters = sorted(clusters.items(), key=lambda kv: max(x[5] for x in kv[1]), reverse=True)

for i, (k, items) in enumerate(sorted_clusters[:25], 1):
    proto, target, defect = k
    max_tvl = max(x[5] for x in items)
    sev = items[0][4]
    fids = [x[0] for x in items]
    print(f"{i:2d}. [{proto}] {target} ({defect}) - Sev: {sev} - Max TVL: ${max_tvl:,.0f} - Rows: {len(items)} ({', '.join(fids[:2])})")

conn.close()
