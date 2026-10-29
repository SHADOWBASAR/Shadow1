---
name: specification-author
package: shadow-agent-specification-author
description: AI specification author generating PropertySpec models, Move 2024 #[ext(spec(prove))] specs, Certora cvlm rules, and Belobog test oracles
linked_module: src/sui_audit_workflow/property_spec.py
---

# Agent Profile: `specification-author`

## Verantwortung in der 3-Ebenen-Architektur (Erkenntnis-, Ausführungs- & Vertrauensebene)
- **Aufgabe:** AI specification author generating PropertySpec models, Move 2024 #[ext(spec(prove))] specs, Certora cvlm rules, and Belobog test oracles
- **Input:** Komprimiertes 6-Felder-`MinimalAiContextPacket` ($\le 1.500$ Tokens) aus `crates/context-builder`.
- **Output:** Streng schema-validierte Artefakte (`PropertySpec`, `ValidationDecision`, `CuratedDomainFinding` oder `MaintenanceRepairAction`).
- **Eiserne Regel:** Keine unbewiesene Hypothese darf ohne das 5-Stufen Anti-False-Positive Gate und unabhängige Zweit-Solver-Familie auf `CONFIRMED` gesetzt werden.
