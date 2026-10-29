# `shadow-agent-skeptic` (`agents/skeptic`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Adversarial skeptic verifying counterexamples, enforcing dual-solver-family independence, and disproving false positives

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/anti_false_positive_validator.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
