# `shadow-scheduler` (`crates/scheduler`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Priority task queue with 10 deterministic triggers, UCB1 bandit (15% exploration reserve), MAP-Elites, and 8-state Markov machine

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/scheduler_mmode.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
