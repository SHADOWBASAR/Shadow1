---
name: maintenance
package: shadow-agent-maintenance
description: Isolated self-healing adapter repair, Belobog harness initializer, and package upgrade STALE cascade maintenance agent
linked_module: src/sui_audit_workflow/memory_graph.py
---

# Agent Profile: `maintenance`

## Verantwortung in der 3-Ebenen-Architektur (Erkenntnis-, Ausführungs- & Vertrauensebene)
- **Aufgabe:** Isolated self-healing adapter repair, Belobog harness initializer, and package upgrade STALE cascade maintenance agent
- **Input:** Komprimiertes 6-Felder-`MinimalAiContextPacket` ($\le 1.500$ Tokens) aus `crates/context-builder`.
- **Output:** Streng schema-validierte Artefakte (`PropertySpec`, `ValidationDecision`, `CuratedDomainFinding` oder `MaintenanceRepairAction`).
- **Eiserne Regel:** Keine unbewiesene Hypothese darf ohne das 5-Stufen Anti-False-Positive Gate und unabhängige Zweit-Solver-Familie auf `CONFIRMED` gesetzt werden.
