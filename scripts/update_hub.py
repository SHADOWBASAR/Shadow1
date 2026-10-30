with open('00-NAVIGATION-HUB.md', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

new_vip_entry = '> 1. **[17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md)**: **Master Cluster Verifikation, Live-Status & Zero-Day Entdeckungsbericht (v5.2)**: Lückenloser Nachweis über die Erkennung echter Zero-Days (Ghost Debt Drift in NAVI Prime, APM Stale-Window Collateral Lockout / DoS, Pyth Confidence-Interval Skew, LST-Clamping Freeze, Flash-Loan Missing Pool-ID), Multi-Protokoll PTB-Kombinatorik (NAVI, Cetus, DeepBook v3), 8-Regel Anti-FP Gate, 100% verifizierter Status aller 5 Hardware-Knoten (Ubuntu PC Neo4j PID 26150 mit 2 Reverse-SSH-Tunneln, Jetson Orin Nano PID 684804, Spot VM 1 Heavy Fuzzer mit nativem Belobog & Port 9000 RPC Shim, Spot VM 2 Prover Cluster ohne Belobog, Windows Host) und persistenter Speicher (GCS Snapshots & BQ 95 Tabellen).\n'

# Find the line starting with '> 1. **[14_MULTI_TIER'
for i, line in enumerate(lines):
    if line.startswith('> 1. **[14_MULTI_TIER'):
        lines[i] = lines[i].replace('> 1.', '> 2.')
        lines.insert(i, new_vip_entry)
        break

with open('00-NAVIGATION-HUB.md', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("00-NAVIGATION-HUB.md updated successfully with doc 17.")
