# `shadow-observability` (`crates/observability`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
OpenTelemetry traces, Prometheus metrics, 9-link system reliability matrix (A_total = 99.69%), and Poisson yield telemetry

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/cloud_sync.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
