# `shadow-adapter-rust-fuzz` (`adapters/rust-fuzz`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
cargo-fuzz and libFuzzer harnesses for internal Rust workspace parsers, Rkyv/Postcard serializers, and adapters

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/framework_adapters.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
