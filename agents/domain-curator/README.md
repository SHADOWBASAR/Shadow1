# `shadow-agent-domain-curator` (`agents/domain-curator`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Move security domain curator managing Groups 1-3 (MVD v3.0, Solodit, MoveScanner 12 templates, Cetus/Typus calibration pairs) with SHA-256 deduplication

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `src/sui_audit_workflow/knowledge_store.py`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
