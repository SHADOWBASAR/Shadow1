# `shadow-adapter-sui-simulation` (`adapters/sui-simulation`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Tonic gRPC HTTP/2 client and PARALLAX sui-fork state snapshot replayer (5,000 dry-runs/s)

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/parallax_fork.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
