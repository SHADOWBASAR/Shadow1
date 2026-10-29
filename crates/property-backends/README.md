# `shadow-property-backends` (`crates/property-backends`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
4-Artifact Compiler generating Belobog concolic oracles, Asymptotic Sui Prover #[ext(spec(prove))] specs, Move #[test] tests, and PARALLAX replay payloads

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/property_spec.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
