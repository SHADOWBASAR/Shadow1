# `shadow-model-router` (`crates/model-router`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Selective task routing across Argon, Flash, Azure AI Foundry model-router (500k TPM), and local workers with PUMA context hygiene

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/scheduler_mmode.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
