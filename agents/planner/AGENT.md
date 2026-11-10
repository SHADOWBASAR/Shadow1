---
name: planner
package: shadow-agent-planner
description: Strategic campaign planner selecting hypotheses, 4D Triplets (E1 x F2 x F1), 796 CPG goals, and Movy v0.0.4 verification tools
linked_module: src/sui_audit_workflow/asi_arch_swarm.py
---

# Agent Profile: `planner`

## Verantwortung im Closed-Loop Kognitionszyklus (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`)
- **Phase:** **COGNITIVE 2 (Invarianten-Planung & Kampagnen-Steuerung)**
- **Aufgabe:** Strategische Auswahl von Fuzzing- und Verifikations-Zielen aus dem 4D MAP-Elites Suchraum ($737.280 \to 796$ CPG-Ziele), Zuweisung von 4D-Triplets ($E \times F \times C$) und Steuerung des Discounted UCB1 Schedulers ($\gamma = 0{,}95$, $\epsilon_{\text{explore}} = 0{,}15$).
- **Zero-Belobog Doktrin:** Belobog ist vollständig außer Betrieb (`wir nutzen belobog nicht mehr`). Alle Ausführungspläne richten sich exklusiv auf **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** und die **8 orthogonalen Verifikationsframeworks** (`sui-prover`, `Certora CVLM`, `cvc5 + Z3`, `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `PARALLAX / sui-fork-real`).
- **Input:** 796 CPG-Ziele aus Cognitive 1, historische Trajektorien aus Sophia III SQLite (`asi_arch_memory.db`) und UCB1-Gewichte aus `cognee_feedback.json`.
- **Output:** Validierte Kampagnen-Pläne (`AuditCampaignPlan`), 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix Direktiven und Scheduler-Konfigurationen.
- **Eiserne Regel:** Erzwingt die strikte Einhaltung der Anti-FP Pipeline (`Gate A` $\to$ `Gate B` $\ge 93{,}46\%$ $\to$ `Gate D` $\to$ `Gate C`) für jeden Ausführungszweig.
