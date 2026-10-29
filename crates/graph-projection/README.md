# `shadow-graph-projection` (`crates/graph-projection`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
In-memory bit-vector graph projection for sub-millisecond traversal and zero-token capability reachability

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/dual_graph.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
