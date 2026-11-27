with open('00-NAVIGATION-HUB.md', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

new_vip_entry = '> 1. **[19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md](file:///C:/Users/User/Desktop/Shadow1/docs/19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md)**: **Formale Move Prover Spezifikationen (MSL), Z3 SMT & Anti-FP Falsifikationsbeweise (v5.4)**: Exakte mathematische Spezifikationen (`spec module`, `ensures`, `aborts_if`) für alle 5 neuen Zero-Days (APM Lockout DoS, Ghost Debt Drift, Pyth Confidence Skew, LST Slashing Freeze, Dust Repay Pollution), Anti-FP Gate 8-Regel Beweise und produktionsreife Move-Patches.\n'

for i, line in enumerate(lines):
    if line.startswith('> 1. **[18_INTERCONNECTED'):
        lines[i] = lines[i].replace('> 1.', '> 2.')
        lines.insert(i, new_vip_entry)
        break

with open('00-NAVIGATION-HUB.md', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("00-NAVIGATION-HUB.md updated with doc 19.")

