with open('00-NAVIGATION-HUB.md', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

new_vip_entry = '> 1. **[18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md)**: **Kanonische Cross-Protocol Interaktionsmatrix & Zero-Day Aktionsplan (v5.3)**: Vollständige Vernetzung aller 16 verifizierten Befunde ($6.678.000 TVL-Risiko), Mermaid Cross-Protocol Interaktionsgraph (NAVI, Cetus, DeepBook v3, Suilend, Bucket, LST), detaillierte Root-Causes, Move-Bytecode-Mechanismen, Gegenbeispiele, formale Move Prover Spezifikationen, Anti-FP 8-Regel-Beweise und Immunefi Responsible Disclosure Aktionsplan.\n'

# Find the line starting with '> 1. **[17_MASTER'
for i, line in enumerate(lines):
    if line.startswith('> 1. **[17_MASTER'):
        lines[i] = lines[i].replace('> 1.', '> 2.')
        lines.insert(i, new_vip_entry)
        break

with open('00-NAVIGATION-HUB.md', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("00-NAVIGATION-HUB.md updated successfully with doc 18.")

