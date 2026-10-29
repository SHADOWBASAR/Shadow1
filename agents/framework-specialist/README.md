# `shadow-agent-framework-specialist` (`agents/framework-specialist`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Tool output interpreter, framework-logic inspector, and verification error specialist diagnosing harness blocks and vacuous proofs

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/framework_execution_matrix.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
