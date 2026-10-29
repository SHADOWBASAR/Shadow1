# `shadow-agent-planner` (`agents/planner`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
ADK strategic campaign planner selecting hypotheses, 4D Triplets (E1 x F2 x F1), and verification tools

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/asi_arch_swarm.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
