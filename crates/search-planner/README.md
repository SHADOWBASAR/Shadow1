# `shadow-search-planner` (`crates/search-planner`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
3-Tier Search Cascade gating (Local -> Cloud -> External) and 3-Stage Combinatorial Graph Filter (4,060 -> 796 missions)

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/search_planner.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
