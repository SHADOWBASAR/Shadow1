# `shadow-adapter-sui-compiler` (`adapters/sui-compiler`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Authoritative Sui Move compiler diagnostic, ability verifier, and SHA3-256 package bytecode digest extractor

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/vm_execution_bridge.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
