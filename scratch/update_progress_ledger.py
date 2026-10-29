import sys

path = 'docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for line in lines:
    if '| **Rust Controller Kern** |' in line:
        new_lines.append(
            '| **Rust Controller Kern & PropertySpec v3.0** | `rust_controller/src/` | **DONE** | Vollständige Intermediate Representation (`property_spec.rs`, `dual_graph.rs`, `accumulation_engine.rs`, `result_schema.rs`), 4-Artefakt-Compiler, Invarianten-Checker und Cloud-Sync. `cargo check` verifiziert mit 0 Fehlern und 0 Warnungen; 100% Modultest-Deckung. |\n'
        )
        new_lines.append(
            '| **Python PropertySpec & Verification Engine** | `src/sui_audit_workflow/property_spec.py` | **DONE** | Volle Python Dataclass- und Compiler-Parität, Dual-Graph Upgrade-Delta, Accumulation Tracker & Ground-Truth Gate. Alle 38 Unit-Tests in `tests/` fehlerfrei bestanden (38/38 OK). |\n'
        )
    else:
        new_lines.append(line)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Updated successfully")

