---
name: planner
package: shadow-agent-planner
description: ADK strategic campaign planner selecting hypotheses, 4D Triplets (E1 x F2 x F1), and verification tools
linked_module: src/sui_audit_workflow/asi_arch_swarm.py
---

# Agent Profile: `planner`

## Verantwortung in der 3-Ebenen-Architektur (Erkenntnis-, Ausführungs- & Vertrauensebene)
- **Aufgabe:** ADK strategic campaign planner selecting hypotheses, 4D Triplets (E1 x F2 x F1), and verification tools
- **Input:** Komprimiertes 6-Felder-`MinimalAiContextPacket` ($\le 1.500$ Tokens) aus `crates/context-builder`.
- **Output:** Streng schema-validierte Artefakte (`PropertySpec`, `ValidationDecision`, `CuratedDomainFinding` oder `MaintenanceRepairAction`).
- **Eiserne Regel:** Keine unbewiesene Hypothese darf ohne das 5-Stufen Anti-False-Positive Gate und unabhängige Zweit-Solver-Familie auf `CONFIRMED` gesetzt werden.
