# `shadow-adapter-sui-prover` (`adapters/sui-prover`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Subprocess adapter for Asymptotic Sui Move Prover (specs/ companion package with #[ext(spec(prove))]), Boogie/Z3/cvc5, and Certora cvlm

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/prover_smt.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
