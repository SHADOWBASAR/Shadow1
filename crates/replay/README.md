# `shadow-replay` (`crates/replay`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Isolated transaction execution via SimulateTransaction (5,000 dry-runs/s) and Temporal Accumulation Engine (6 hidden patterns, Delta_accum)

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/accumulation_engine.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
