# `shadow-agent-maintenance` (`agents/maintenance`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Isolated self-healing adapter repair, Belobog harness initializer, and package upgrade STALE cascade maintenance agent

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/memory_graph.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
