# `shadow-agent-specification-author` (`agents/specification-author`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
AI specification author generating PropertySpec models, Move 2024 #[ext(spec(prove))] specs, Certora cvlm rules, and Belobog test oracles

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/property_spec.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
