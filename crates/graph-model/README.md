# `shadow-graph-model` (`crates/graph-model`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Strongly typed schema definitions for Protocol Graph (13 nodes/9 edges) and Execution Graph (11 nodes/8 edges) with Provenance

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/dual_graph.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
